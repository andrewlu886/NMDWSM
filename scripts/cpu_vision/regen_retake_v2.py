"""Rebuild retake-cases.json for the locked phase-1b configs without touching selection.json or results.json.

Replies do not affect which images are accepted, so this does not reopen the validation-only selection.
"""
import json
import sys
from pathlib import Path
import torch
from common import MODEL_DIR, ROOT
from text_v3 import load_official
from gemma_transcribe import PROMPT_HASH
from crossread_v2 import decide, partial_identity, retake_reply
from evaluate_text_v3 import heads

run, out = Path(sys.argv[1]), Path(sys.argv[2])
report = json.loads((run / 'report.json').read_text(encoding='utf-8'))
split = json.loads(Path(report['split']).read_text(encoding='utf-8'))
features = torch.load(run / 'features.pt', weights_only=True)
ocr = {**json.loads((ROOT / '.cache/cpu-vision/ocr.json').read_text(encoding='utf-8')),
       **json.loads((run / 'ocr.json').read_text(encoding='utf-8'))}
extra = json.loads((run / 'text-v3-official/ocr-second-pass.json').read_text(encoding='utf-8'))
table = load_official(run / 'official-sku-codes.json')
gemma = json.loads((out / 'gemma-transcriptions.json').read_text(encoding='utf-8'))
chosen = json.loads((out / 'selection.json').read_text(encoding='utf-8'))['chosen']
live_meta = json.loads((MODEL_DIR / 'metadata.json').read_text(encoding='utf-8'))
models = {'live': (live_meta, heads(MODEL_DIR, live_meta)), 'v4': (report, heads(run, report))}
sets = {'validation': lambda r: r['split'] == 'validation',
        'fixedComparisonTest': lambda r: r['split'] == 'test' and r['origin'] == 'old' and not r.get('libraryReference'),
        'newClassTest': lambda r: r['split'] == 'test' and r['origin'] == 'new', 'holdout2': lambda r: r['split'] == 'holdout2'}
cases = []
for model_name, config in chosen.items():
    _, mode, threshold = config.split('|')
    meta, layer = models[model_name]
    for name, keep in sets.items():
        subset = [r for r in split['rows'] if keep(r)]
        with torch.no_grad():
            f = torch.stack([features[r['sha256']] for r in subset])
            probs = {k: (layer[k][0](f) / layer[k][1]).softmax(1).numpy() for k in layer}
        for i, r in enumerate(subset):
            fam = dict(zip(meta['families'], map(float, probs['familyHead'][i])))
            br = dict(zip(meta['brands'], map(float, probs['brandHead'][i])))
            easy = [tuple(x) for x in ocr.get(r['sha256'], [])] + [tuple(x) for x in extra.get(r['sha256'], [])]
            g = gemma[f"{r['sha256']}:{PROMPT_HASH}:v2"]
            label, reason, used = decide(mode, easy, lambda: g, meta['labels'], table, meta['policy'], float(threshold),
                                         probs['head'][i], fam, br)
            if not label:
                identity = partial_identity(easy, g if used else None, float(threshold))
                cases.append({'config': config, 'set': name, 'image': r['relative'].replace('\\', '/'), 'truth': r['label'],
                              'reason': reason, 'partialIdentity': identity, 'reply': retake_reply(reason, identity)})
(out / 'retake-cases.json').write_text(json.dumps(cases, ensure_ascii=False, indent=2), encoding='utf-8')
print(len(cases))
