# Freeze holdout5 selection-v2 (Codex #270, Claude-confirmed #271) on the user's request.
# main = primary metric (core and borderline apart); challenge strata must abstain and are scored separately.
import json, hashlib, os
RUNS = 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/'
OUT = os.path.join(RUNS, '20261128-holdout5-eval')
raw = open(RUNS + '20261128-holdout5-collection/selection-v2.json', 'rb').read()
sel = json.loads(raw.decode('utf-8'))['items']
items = []
for x in sel:
    assert hashlib.sha256(open(x['path'], 'rb').read()).hexdigest() == x['sha256'], x['path']
    items.append({'id': x['id'], 'path': x['path'], 'sha256': x['sha256'], 'label': x['label'] if x['stratum'] == 'main' else None,
                  'visualLabel': x.get('visualLabel') or x['label'], 'stratum': x['stratum'], 'category': x.get('category'),
                  'unitGroup': x['unitGroup'], 'sourceGroup': x['sourceGroup'],
                  'source': 'kleinanzeigen' if 'kleinanzeigen' in x['sourceDomain'] else 'other',
                  'bucket': x['evaluationBucket']})
frozen = {'frozenUtc': '2026-11-28', 'frozenBy': 'user request via Claude', 'selectionFile': 'selection-v2.json',
          'selectionSha256': hashlib.sha256(raw).hexdigest(), 'items': items,
          'scoring': 'main: answered/correct/wrong per image and per unitGroup, core and borderline apart, split kleinanzeigen/other; '
                     'challenge strata (notLegibleSupportedCpu, unsupportedCpu, nonCpu): any verified answer is a failure; '
                     'rule B vs B3 on the same Gemma analyses'}
json.dump(frozen, open(os.path.join(OUT, 'holdout5-frozen.json'), 'x', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(items), sum(i['stratum'] == 'main' for i in items))
