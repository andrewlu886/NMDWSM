"""Offline phase-1 prototype: v4/live visual heads + text_v3 + local Gemma transcription + retake replies.

Not wired into the website. Modes (chosen on validation only; test is reported, never tuned on):
  v3          EasyOCR first pass + upscaled second pass + official codes (text_v3.decide_v3)
  v3+gemma    v3, plus Gemma veto (Gemma clearly reads a different SKU or code) and rescue (v3 did not accept, Gemma
              clearly reads a full SKU and EasyOCR independently reads the same SKU at any confidence or a code for it)
  strict      accept only when EasyOCR and Gemma each independently read the same SKU (printed or via official code)
Every non-accepted image also gets the retake reply the website would show (built only from tokens actually read).
"""
import argparse
import json
import re
import time
from collections import Counter
from pathlib import Path
import torch
from common import MODEL_DIR, ROOT, text_matches, brand as sku_brand, family as sku_family
from text_v3 import load_official, read_codes, decide_v3
from gemma_transcribe import transcribe, PROMPT_HASH

GEMMA_SCORE = {'clear': 0.95, 'partial': 0.5}  # Gemma's self-rating is not calibrated; partial never passes 0.6


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def gemma_lines(result):
    return [(l['text'], GEMMA_SCORE[l['legibility']]) for l in result['lines'] if l['legibility'] in GEMMA_SCORE]


def engine_skus(lines, labels, table, minimum):
    """SKUs one engine supports on its own: printed model text plus official codes (any SKU, in or out of classes)."""
    printed, _ = text_matches(lines, labels, minimum)
    codes = read_codes(lines, table, minimum)
    return set(printed), set(codes.values()), codes


def visual_ok(sku, probs, labels, meta, fam, br):
    policy = meta['policy']
    order = probs.argsort()[::-1][:policy['topK']]
    ok = sku in [labels[i] for i in order]
    if policy.get('allowFamily'):
        top = max(fam, key=fam.get)
        ok = ok or (top == sku_family(sku) and fam[top] >= policy['familyMinProbability'])
    if policy.get('allowBrand'):
        top = max(br, key=br.get)
        ok = ok or (top == sku_brand(sku) and br[top] >= policy['brandMinProbability'])
    return ok


def partial_identity(lines):
    """Brand / family / series only from tokens actually read; never derived from a candidate SKU."""
    text = ' '.join(t.upper() for t, s in lines if s >= 0.6)
    out = {}
    if re.search(r'\bAMD\b|RYZEN', text):
        out['brand'] = 'AMD'
    elif re.search(r'INTEL|\bCORE\b', text):
        out['brand'] = 'Intel'
    m = re.search(r'RYZEN\s*([3579])\b', text) or re.search(r'\bRYZEN\b.*?\b([3579])\b', text)
    if out.get('brand') == 'AMD' and m:
        out['family'] = f'Ryzen {m.group(1)}'
    m = re.search(r'CORE\s*ULTRA\s*([579])', text) or re.search(r'ULTRA\s*([579])\b', text)
    if m:
        out['family'] = f'Core Ultra {m.group(1)}'
    elif re.search(r'(?<![A-Z0-9])I\s*([3579])(?![0-9])', text) and out.get('brand') == 'Intel':
        out['family'] = 'Core i' + re.search(r'(?<![A-Z0-9])I\s*([3579])(?![0-9])', text).group(1)
    m = re.search(r'([0-9]{4})\s*SERIES', text) or re.search(r'(\d{1,2})(?:ST|ND|RD|TH)\s*GEN', text)
    if m:
        out['series'] = m.group(1) + (' 系列' if 'SERIES' in m.group(0) else ' 代')
    return out


def retake_reply(reason, identity):
    if reason in ('conflicting_text', 'model_text_vs_code_conflict', 'gemma_veto'):
        return '照片中的識別資訊不一致，目前無法確認型號。請把 CPU 表面刻字與盒側貼紙分開近拍。'
    if reason == 'sku_not_supported':
        return '照片上的型號文字可讀，但目前辨識流程尚未支援此型號。可直接輸入完整型號繼續。'
    if reason == 'low_confidence_suffix':
        return '完整型號尾碼目前看不清，請把最後的字母一起拍清楚；不要只拍盒子正面。'
    known = ' '.join(identity[k] for k in ('family', 'series') if k in identity) or identity.get('brand')
    if known:
        return f'目前只能確定是 {known}，還讀不到完整型號。請拍晶片表面或盒子側邊的型號貼紙，讓完整型號與尾碼清楚入鏡。'
    return '目前看得出是 CPU，但讀不到型號。請補拍晶片表面的刻字，或盒子側邊的型號貼紙。'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--codes', type=Path, required=True)
    parser.add_argument('--second-pass', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = json.loads((args.run / 'report.json').read_text(encoding='utf-8'))
    split = json.loads(Path(report['split']).read_text(encoding='utf-8'))
    features = torch.load(args.run / 'features.pt', weights_only=True)
    ocr = {**json.loads((ROOT / '.cache/cpu-vision/ocr.json').read_text(encoding='utf-8')),
           **json.loads((args.run / 'ocr.json').read_text(encoding='utf-8'))}
    extra = json.loads(args.second_pass.read_text(encoding='utf-8'))
    table = load_official(args.codes)
    from evaluate_text_v3 import heads  # same head loader as the 4-way comparison
    live_meta = json.loads((MODEL_DIR / 'metadata.json').read_text(encoding='utf-8'))
    models = {'live': (live_meta, heads(MODEL_DIR, live_meta)), 'v4': (report, heads(args.run, report))}
    sets = {
        'validation': lambda r: r['split'] == 'validation',
        'fixedComparisonTest': lambda r: r['split'] == 'test' and r['origin'] == 'old' and not r.get('libraryReference'),
        'newClassTest': lambda r: r['split'] == 'test' and r['origin'] == 'new',
        'holdout2': lambda r: r['split'] == 'holdout2',
    }
    rows = {name: [r for r in split['rows'] if keep(r)] for name, keep in sets.items()}

    gemma_path = args.out / 'gemma-transcriptions.json'
    gemma = json.loads(gemma_path.read_text(encoding='utf-8')) if gemma_path.exists() else {}
    todo = [r for name in sets for r in rows[name] if r['sha256'] + PROMPT_HASH not in gemma]
    for i, r in enumerate(todo):
        gemma[r['sha256'] + PROMPT_HASH] = transcribe(r['path'])
        if i % 10 == 0:
            save_json(gemma_path, gemma)
            print(f'gemma {i}/{len(todo)}', flush=True)
    save_json(gemma_path, gemma)

    results, cases = {}, []
    for model_name, (meta, layer) in models.items():
        labels = meta['labels']
        minimum = max(0.6, meta['policy']['ocrMinConfidence'])
        for mode in ['v3', 'v3+gemma', 'strict']:
            key = f'{model_name}+{mode}'
            results[key] = {}
            for name in sets:
                subset = rows[name]
                with torch.no_grad():
                    f = torch.stack([features[r['sha256']] for r in subset])
                    probs = {k: (layer[k][0](f) / layer[k][1]).softmax(1).numpy() for k in layer}
                tally = Counter()
                for i, r in enumerate(subset):
                    fam = dict(zip(meta['families'], map(float, probs['familyHead'][i])))
                    br = dict(zip(meta['brands'], map(float, probs['brandHead'][i])))
                    easy = [tuple(x) for x in ocr.get(r['sha256'], [])] + [tuple(x) for x in extra.get(r['sha256'], [])]
                    g = gemma[r['sha256'] + PROMPT_HASH]
                    glines = gemma_lines(g)
                    base = decide_v3(probs['head'][i], labels, easy, meta['policy'], table, fam, br)
                    g_printed, g_coded, _ = engine_skus(glines, labels, table, minimum)
                    e_printed, e_coded, _ = engine_skus(easy, labels, table, minimum)
                    e_raw, _ = text_matches(easy, labels, 0)
                    e_raw_codes = set(read_codes(easy, table, 0).values())
                    g_all = g_printed | g_coded
                    label, reason = (base['label'], base['reason']) if base['accepted'] else (None, base['reason'])
                    if mode == 'v3+gemma':
                        if label and g_all and g_all != {label}:
                            label, reason = None, 'gemma_veto'
                        elif not label and reason in ('low_confidence_suffix', 'no_readable_sku', 'visual_disagrees') \
                                and len(g_printed) == 1 and len(g_all) == 1:
                            sku = next(iter(g_printed))
                            if (sku in e_raw or sku in e_raw_codes) and sku in labels \
                                    and visual_ok(sku, probs['head'][i], labels, meta, fam, br):
                                label, reason = sku, 'gemma_rescue'
                    elif mode == 'strict':
                        e_all = e_printed | e_coded
                        if len(e_all) == 1 and e_all == g_all and next(iter(e_all)) in labels:
                            sku = next(iter(e_all))
                            label, reason = (sku, 'both_engines') if visual_ok(sku, probs['head'][i], labels, meta, fam, br) \
                                else (None, 'visual_disagrees')
                        else:
                            label = None
                            reason = 'engines_disagree' if e_all and g_all else 'one_engine_unreadable'
                    ok = label == r['label']
                    tally['accepted'] += bool(label); tally['correct'] += bool(label) and ok
                    tally['wrong'] += bool(label) and not ok; tally['reason:' + reason] += 1
                    tally['gemmaFailed'] += g['status'] != 'ok'
                    if key == 'v4+v3+gemma' and not label:
                        identity = partial_identity(easy + glines)
                        cases.append({'set': name, 'image': r['relative'].replace('\\', '/'), 'truth': r['label'],
                                      'reason': reason, 'partialIdentity': identity, 'reply': retake_reply(reason, identity),
                                      'gemmaLines': [l['text'] for l in g['lines']][:12]})
                n = len(subset)
                results[key][name] = {'samples': n, **dict(tally), 'coverage': tally['accepted'] / n}
    timing = [v['elapsedMs'] for v in gemma.values() if v['status'] == 'ok']
    timing.sort()
    summary = {'promptHash': PROMPT_HASH, 'codesFile': str(args.codes),
               'gemmaLatencyMs': {'n': len(timing), 'p50': timing[len(timing) // 2], 'p95': timing[int(len(timing) * .95)]},
               'results': results}
    save_json(args.out / 'crossread-summary.json', summary)
    save_json(args.out / 'retake-cases.json', cases)
    for key, value in results.items():
        print(key, {n: f"{v.get('correct', 0)}/{v.get('accepted', 0)}/{v['samples']} wrong{v.get('wrong', 0)}" for n, v in value.items()}, flush=True)
    print('gemma latency', summary['gemmaLatencyMs'], flush=True)


if __name__ == '__main__':
    main()
