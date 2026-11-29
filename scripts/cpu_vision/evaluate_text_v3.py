"""Compare {live model, v4 candidate} x {current text rules, text_v3 (official codes)} on the same held-out images.

Both checkpoints share the same frozen ImageNet backbone, so visual scores come from the cached features of the v4 run
and each model's own heads/temperatures. Only OCR is re-run: second-pass lines are cached in the output directory.
Each model keeps the fusion policy it chose on its own validation set; nothing here is tuned on test.
"""
import argparse
import json
from collections import Counter
from pathlib import Path
import torch
from common import ROOT, MODEL_DIR, decide
from text_v2 import second_pass
from text_v3 import load_official as load_codes, decide_v3 as decide_v2, parser_coverage


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def heads(directory, metadata):
    checkpoint = torch.load(directory / 'model.pt', map_location='cpu', weights_only=True)
    out = {}
    for key, size, temp in [('head', len(metadata['labels']), metadata['temperature']),
                            ('familyHead', len(metadata['families']), metadata['familyTemperature']),
                            ('brandHead', 2, metadata['brandTemperature'])]:
        layer = torch.nn.Linear(960, size)
        layer.load_state_dict(checkpoint[key])
        out[key] = (layer.eval(), temp)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', type=Path, required=True, help='models/cpu-vision/runs/20261122-train-v4')
    parser.add_argument('--codes', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    report = json.loads((args.run / 'report.json').read_text(encoding='utf-8'))
    split = json.loads(Path(report['split']).read_text(encoding='utf-8'))
    features = torch.load(args.run / 'features.pt', weights_only=True)
    ocr = {**json.loads((ROOT / '.cache/cpu-vision/ocr.json').read_text(encoding='utf-8')),
           **json.loads((args.run / 'ocr.json').read_text(encoding='utf-8'))}
    live_meta = json.loads((MODEL_DIR / 'metadata.json').read_text(encoding='utf-8'))
    models = {'live': (live_meta, heads(MODEL_DIR, live_meta)),
              'v4': (report, heads(args.run, report))}
    codes = load_codes(args.codes)

    sets = {
        'fixedComparisonTest': lambda r: r['split'] == 'test' and r['origin'] == 'old' and not r.get('libraryReference'),
        'newClassTest': lambda r: r['split'] == 'test' and r['origin'] == 'new',
        'holdout2': lambda r: r['split'] == 'holdout2',
        'validation': lambda r: r['split'] == 'validation',
    }
    rows = {name: [r for r in split['rows'] if keep(r)] for name, keep in sets.items()}
    extra_path = args.out / 'ocr-second-pass.json'
    extra = json.loads(extra_path.read_text(encoding='utf-8')) if extra_path.exists() else {}
    import easyocr
    reader = easyocr.Reader(['en'], gpu=False, model_storage_directory=str(MODEL_DIR / 'ocr'), download_enabled=False, verbose=False)
    todo = [r for name in sets for r in rows[name] if r['sha256'] not in extra]
    for i, r in enumerate(todo):
        extra[r['sha256']] = second_pass(reader, r['path'], ocr.get(r['sha256'], []))
        if i % 20 == 0:
            save_json(extra_path, extra)
            print(f'second pass {i}/{len(todo)}', flush=True)
    save_json(extra_path, extra)

    results, detail = {}, {}
    for model_name, (meta, layer) in models.items():
        labels = meta['labels']
        for rule in ['current', 'v2']:
            key = f'{model_name}+{rule}'
            results[key], detail[key] = {}, {}
            for name in sets:
                subset = rows[name]
                with torch.no_grad():
                    f = torch.stack([features[r['sha256']] for r in subset])
                    probs = {k: (layer[k][0](f) / layer[k][1]).softmax(1).numpy() for k in layer}
                accepted = correct = 0
                reasons = Counter()
                items = []
                for i, r in enumerate(subset):
                    fam = dict(zip(meta['families'], map(float, probs['familyHead'][i])))
                    br = dict(zip(meta['brands'], map(float, probs['brandHead'][i])))
                    lines = [tuple(x) for x in ocr.get(r['sha256'], [])]
                    if rule == 'v2':
                        lines += [tuple(x) for x in extra.get(r['sha256'], [])]
                        res = decide_v2(probs['head'][i], labels, lines, meta['policy'], codes, fam, br)
                    else:
                        res = decide(probs['head'][i], labels, lines, meta['policy'], fam, br)
                    ok = res['accepted'] and res['label'] == r['label']
                    accepted += res['accepted']; correct += ok
                    reasons[res['reason']] += 1
                    items.append({'image': r['relative'].replace('\\', '/'), 'truth': r['label'], 'supported': r['label'] in labels,
                                  'accepted': res['accepted'], 'label': res['label'], 'reason': res['reason'],
                                  'codes': res.get('codes', {})})
                n = len(subset)
                results[key][name] = {'samples': n, 'supportedSamples': sum(r['label'] in labels for r in subset),
                                      'accepted': accepted, 'correct': correct,
                                      'precision': correct / accepted if accepted else None,
                                      'coverage': accepted / n, 'correctOfAll': correct / n, 'reasons': dict(reasons)}
                detail[key][name] = items
    save_json(args.out / 'comparison.json', {'codesFile': str(args.codes), 'parserCoverage': parser_coverage(codes), 'results': results})
    save_json(args.out / 'comparison-detail.json', detail)
    for key, value in results.items():
        print(key, {name: f"{v['correct']}/{v['accepted']} of {v['samples']}" for name, v in value.items()}, flush=True)


if __name__ == '__main__':
    main()
