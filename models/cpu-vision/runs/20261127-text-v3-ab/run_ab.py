# A/B on the full website Recognizer: A = current common.decide, B = text_v3.decide_v3 (official code check).
# Same live model (20261127 candidate). No thresholds are tuned here; B uses the model's own validation policy.
import sys, json, time, os
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common, text_v3
RUN = os.path.dirname(os.path.abspath(__file__))
table = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json')
original = common.decide
def decide_b(probabilities, labels, lines, policy, family_probabilities=None, brand_probabilities=None):
    r = text_v3.decide_v3(probabilities, labels, lines, policy, table, family_probabilities, brand_probabilities)
    r['textVerified'] = r['accepted']
    r['fusionEligible'] = r['accepted']
    return r
plan = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261126-12100-fix/split-plan.json', encoding='utf-8'))
rows = [r for r in plan['rows'] if r.get('split') in ('validation', 'test', 'holdout2')]
def setname(r):
    if r['split'] in ('validation', 'holdout2'): return r['split']
    if r['origin'] == 'new': return 'newClassTest'
    return 'approvedReferenceDiagnostic' if r.get('libraryReference') else 'fixedComparisonTest'
rec_ = common.Recognizer()
out = []
for i, r in enumerate(rows):
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    rec = {'set': setname(r), 'path': r['path'], 'label': r['label'], 'sha256': r['sha256'],
           'category': '盒裝' if os.sep + '盒裝' + os.sep in r['path'] else '散片'}
    arms = [('B', decide_b)] + ([('A', original)] if r['split'] == 'validation' else [])
    for arm, fn in arms:
        common.decide = fn
        t = time.monotonic(); res = rec_.recognize(im.copy())
        rec[arm] = {'accepted': res['accepted'], 'label': res.get('label'), 'reason': res.get('reason'),
                    'codes': res.get('codes'), 'seconds': round(time.monotonic() - t, 2)}
    common.decide = original
    out.append(rec)
    if i % 25 == 0: print(f'{i}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'ab-results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done', len(out))
