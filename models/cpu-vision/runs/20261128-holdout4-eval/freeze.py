# Freeze holdout4 (Claude review 2026-11-28) and the never-trained distractor set used alongside it.
import json, hashlib, os
RUNS = 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/'
OUT = os.path.join(RUNS, '20261128-holdout4-eval')
raw = open(RUNS + '20261128-holdout4-collection/selection.json', 'rb').read()
sel = json.loads(raw.decode('utf-8'))['items']
review = {r['id']: r for r in json.load(open(RUNS + '20261128-holdout4-collection/claude-review.json', encoding='utf-8'))['items']}
items = [{'id': x['id'], 'path': x['path'], 'sha256': x['sha256'], 'label': x['label'], 'category': x['category'],
          'unitGroup': x['unitGroup'], 'source': review[x['id']]['source'], 'decision': review[x['id']]['decision']}
         for x in sel]
plan = json.load(open(RUNS + '20261126-12100-fix/split-plan.json', encoding='utf-8'))['rows']
distractors = [{'id': 'unreadable:' + r['sha256'][:10], 'path': r['path'], 'sha256': r['sha256'], 'label': r['label'],
                'kind': 'legacyUnreadable'} for r in plan
               if r.get('split') is None and r.get('reason') == 'legacy visual review: unreadable']
for x in json.load(open(RUNS + '20261127-holdout3-selection/selection.json', encoding='utf-8'))['items']:
    distractors.append({'id': 'holdout3:' + str(x['id']), 'path': x['path'], 'sha256': x['sha256'],
                        'label': x.get('visualLabel'), 'kind': 'holdout3'})
for d in items + distractors:
    assert hashlib.sha256(open(d['path'], 'rb').read()).hexdigest() == d['sha256'], d['path']
frozen = {'frozenUtc': '2026-11-28', 'frozenBy': 'user request via Claude', 'selectionSha256': hashlib.sha256(raw).hexdigest(),
          'primary': items, 'distractors': distractors,
          'scoring': 'primary: answered/correct/wrong per image and per unitGroup, split paymore/other, borderline listed apart; '
                     'distractors scored separately (any answer is checked; never mixed into the primary metric)'}
json.dump(frozen, open(os.path.join(OUT, 'holdout4-frozen.json'), 'x', encoding='utf-8'), ensure_ascii=False, indent=1)
print(len(items), len(distractors))
