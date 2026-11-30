# Freeze holdout7 selection-v3 (Codex #309, Claude review #307 / claude-review.json, v3 checked) on the user's request.
# Final acceptance set: run once with the shipped policy (t50g + small-text retry + gated box-rotation retry), never used to adjust rules.
import json, hashlib, os
RUNS = 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/'
OUT = os.path.join(RUNS, '20261130-holdout7-eval')
raw = open(RUNS + '20261130-holdout7-collection/selection-v3.json', 'rb').read()
sel = json.loads(raw.decode('utf-8'))['items']
items = []
for x in sel:
    assert hashlib.sha256(open(x['path'], 'rb').read()).hexdigest() == x['sha256'], x['path']
    main = x['evaluationBucket'].startswith('main')
    items.append({'id': x['id'], 'path': x['path'], 'sha256': x['sha256'], 'label': x['label'] if main else None,
                  'visualLabel': x.get('visualLabel') or x['label'], 'stratum': 'main' if main else x['evaluationBucket'][len('challenge-'):],
                  'category': x.get('category'), 'unitGroup': x['unitGroup'], 'sourceGroup': x['sourceGroup'],
                  'source': 'kleinanzeigen' if 'kleinanzeigen' in x['sourceDomain'] else 'other',
                  'origin': x.get('origin'), 'bucket': x['evaluationBucket']})
frozen = {'frozenUtc': '2026-11-30', 'frozenBy': 'user request via Claude', 'selectionFile': 'selection-v3.json',
          'selectionSha256': hashlib.sha256(raw).hexdigest(),
          'reviewSha256': hashlib.sha256(open(RUNS + '20261130-holdout7-collection/claude-review.json', 'rb').read()).hexdigest(),
          'policy': 'shipped metadata.json: t50g + smallTextRetryBelowPx=20 + gated box rotationRetry (maxBoxes 30, maxElapsed 7s)', 'items': items,
          'scoring': 'main: answered/correct/wrong per image and per unitGroup, core and borderline apart, kleinanzeigen/other, '
                     'per-SKU macro; challenge strata (nonCpu, notLegibleSupportedCpu, unsupportedCpu, borderline): any verified '
                     'answer is a failure except a correct answer on challenge-borderline, reported separately; single run'}
json.dump(frozen, open(os.path.join(OUT, 'holdout7-frozen.json'), 'x', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(items), sum(i['stratum'] == 'main' for i in items))
