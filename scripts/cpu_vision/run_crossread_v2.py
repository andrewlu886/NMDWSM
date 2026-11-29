"""Phase-1b run: validation-only selection, written and hashed before any test set is scored.

Steps: (1) Gemma transcription with the strict validator into a fresh cache (cold-start time recorded);
(2) score every model x mode x threshold on validation only; (3) write selection.json with input hashes and
timestamp; (4) only then score test sets for every config (reported) and mark the locked choice; (5) retake cases.
"""
import argparse
import hashlib
import json
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import torch
from common import MODEL_DIR, ROOT
from text_v3 import load_official
from gemma_transcribe import transcribe, PROMPT_HASH, MODEL as GEMMA_MODEL
from crossread_v2 import MODES, decide, partial_identity, retake_reply
from evaluate_text_v3 import heads

THRESHOLDS = (0.6, 0.85)
VALIDATOR = 'v2'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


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
    live_meta = json.loads((MODEL_DIR / 'metadata.json').read_text(encoding='utf-8'))
    models = {'live': (live_meta, heads(MODEL_DIR, live_meta)), 'v4': (report, heads(args.run, report))}
    sets = {
        'validation': lambda r: r['split'] == 'validation',
        'fixedComparisonTest': lambda r: r['split'] == 'test' and r['origin'] == 'old' and not r.get('libraryReference'),
        'newClassTest': lambda r: r['split'] == 'test' and r['origin'] == 'new',
        'holdout2': lambda r: r['split'] == 'holdout2',
    }
    rows = {name: [r for r in split['rows'] if keep(r)] for name, keep in sets.items()}

    # (1) Gemma, fresh cache keyed by image + prompt + validator.
    cache_path = args.out / 'gemma-transcriptions.json'
    gemma = json.loads(cache_path.read_text(encoding='utf-8')) if cache_path.exists() else {}
    key = lambda r: f"{r['sha256']}:{PROMPT_HASH}:{VALIDATOR}"
    todo = [r for name in sets for r in rows[name] if key(r) not in gemma]
    cold = None
    for i, r in enumerate(todo):
        gemma[key(r)] = transcribe(r['path'])
        if i == 0:
            cold = gemma[key(r)]['elapsedMs']
        if i % 10 == 0:
            save_json(cache_path, gemma)
            print(f'gemma {i}/{len(todo)}', flush=True)
    save_json(cache_path, gemma)

    def evaluate(model_name, mode, minimum, name, keep_cases=False):
        meta, layer = models[model_name]
        labels, subset = meta['labels'], rows[name]
        with torch.no_grad():
            f = torch.stack([features[r['sha256']] for r in subset])
            probs = {k: (layer[k][0](f) / layer[k][1]).softmax(1).numpy() for k in layer}
        tally, cases = Counter(), []
        for i, r in enumerate(subset):
            fam = dict(zip(meta['families'], map(float, probs['familyHead'][i])))
            br = dict(zip(meta['brands'], map(float, probs['brandHead'][i])))
            easy = [tuple(x) for x in ocr.get(r['sha256'], [])] + [tuple(x) for x in extra.get(r['sha256'], [])]
            g = gemma[key(r)]
            label, reason, used = decide(mode, easy, lambda: g, labels, table, meta['policy'], minimum,
                                         probs['head'][i], fam, br)
            tally['accepted'] += bool(label)
            tally['correct'] += bool(label) and label == r['label']
            tally['wrong'] += bool(label) and label != r['label']
            tally['gemmaCalls'] += used
            tally['reason:' + reason] += 1
            if keep_cases and not label:
                identity = partial_identity(easy, g if used else None, minimum)
                cases.append({'set': name, 'image': r['relative'].replace('\\', '/'), 'truth': r['label'], 'reason': reason,
                              'partialIdentity': identity, 'reply': retake_reply(reason, identity)})
        return {'samples': len(subset), **dict(tally)}, cases

    configs = [(m, mode, t) for m in models for mode in MODES for t in THRESHOLDS]
    validation = {f'{m}|{mode}|{t}': evaluate(m, mode, t, 'validation')[0] for m, mode, t in configs}
    chosen = {}
    for m in models:
        eligible = [(k, v) for k, v in validation.items() if k.startswith(m + '|') and v.get('wrong', 0) == 0]
        best = max(eligible, key=lambda kv: (kv[1].get('correct', 0), -kv[1].get('gemmaCalls', 0)))
        chosen[m] = best[0]
    selection = {
        'lockedAt': datetime.now(timezone.utc).isoformat(), 'rule': 'per model: most validation correct with 0 wrong; '
        'ties broken by fewer Gemma calls. Test sets are scored only after this file is written.',
        'chosen': chosen, 'validation': validation,
        'inputs': {'officialCodes': sha(args.codes), 'liveModel': sha(MODEL_DIR / 'model.pt'), 'v4Model': sha(args.run / 'model.pt'),
                   'split': sha(report['split']), 'secondPassOcr': sha(args.second_pass), 'gemmaModel': GEMMA_MODEL,
                   'gemmaPromptHash': PROMPT_HASH, 'validator': VALIDATOR,
                   'scripts': {p: sha(Path(__file__).parent / p) for p in
                               ['crossread_v2.py', 'text_v3.py', 'gemma_transcribe.py', 'run_crossread_v2.py', 'common.py']}},
        'gemmaColdStartMs': cold}
    save_json(args.out / 'selection.json', selection)
    selection_sha = sha(args.out / 'selection.json')
    print('locked', chosen, flush=True)

    results, cases = {}, []
    for m, mode, t in configs:
        k = f'{m}|{mode}|{t}'
        results[k] = {'validation': validation[k]}
        for name in ['fixedComparisonTest', 'newClassTest', 'holdout2']:
            results[k][name], _ = evaluate(m, mode, t, name)
    for m, k in chosen.items():
        _, mode, t = k.split('|')
        for name in sets:
            cases += [{**c, 'config': k} for c in evaluate(m, mode, float(t), name, keep_cases=True)[1]]
    timing = sorted(v['elapsedMs'] for v in gemma.values() if v['status'] == 'ok')
    save_json(args.out / 'results.json', {'selectionSha256': selection_sha, 'chosen': chosen, 'results': results,
                                          'gemmaLatencyMs': {'n': len(timing), 'cold': cold, 'p50': timing[len(timing) // 2],
                                                             'p95': timing[int(len(timing) * .95)]},
                                          'gemmaFailures': sum(1 for v in gemma.values() if v['status'] != 'ok')})
    save_json(args.out / 'retake-cases.json', cases)
    for k, v in results.items():
        print(k, {n: f"{x.get('correct', 0)}/{x.get('accepted', 0)}/{x['samples']} w{x.get('wrong', 0)} g{x.get('gemmaCalls', 0)}"
                  for n, x in v.items()}, flush=True)


if __name__ == '__main__':
    main()
