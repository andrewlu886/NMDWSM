# Split B into its two changes on the same live model and full website Recognizer.
# C = official code check only (text and codes both must reach A's 0.85 clear-text level).
# D = A's rules with only the clear-text level lowered from 0.85 to 0.6 (no codes).
import sys, json, time, os, copy
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common, text_v3
from common import text_matches, family, brand, canonical
import numpy as np
RUN = os.path.dirname(os.path.abspath(__file__))
table = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json')
original = common.decide

def decide_c(probabilities, labels, lines, policy, family_probabilities=None, brand_probabilities=None):
    strict = dict(policy, ocrMinConfidence=max(0.85, policy['ocrMinConfidence']))
    r = text_v3.decide_v3(probabilities, labels, lines, strict, table, family_probabilities, brand_probabilities)
    r['textVerified'] = r['accepted']; r['fusionEligible'] = r['accepted']
    return r

def decide_d(probabilities, labels, lines, policy, family_probabilities=None, brand_probabilities=None):
    # copy of common.decide with the clear-text level 0.85 -> 0.6
    order = np.argsort(probabilities)[::-1]
    candidates = [{'model': labels[i], 'score': round(float(probabilities[i]), 5)} for i in order[:5]]
    matches, evidence = text_matches(lines, labels, policy['ocrMinConfidence'])
    agreed = len(matches) == 1 and matches[0] in [item['model'] for item in candidates[:policy['topK']]]
    if len(matches) == 1 and family_probabilities and policy.get('allowFamily'):
        f = max(family_probabilities, key=family_probabilities.get)
        agreed = agreed or (f == family(matches[0]) and family_probabilities[f] >= policy['familyMinProbability'])
    if len(matches) == 1 and brand_probabilities and policy.get('allowBrand'):
        b = max(brand_probabilities, key=brand_probabilities.get)
        agreed = agreed or (b == brand(matches[0]) and brand_probabilities[b] >= policy['brandMinProbability'])
    clear_matches, _ = text_matches(lines, labels, max(0.6, policy['ocrMinConfidence']))
    accepted = bool(agreed and policy['enabled'] and matches == clear_matches)
    return {'accepted': accepted, 'textVerified': accepted, 'model': canonical(matches[0]) if accepted else None,
            'fusionEligible': accepted, 'label': matches[0] if accepted else None, 'candidates': candidates,
            'ocrModels': matches, 'evidence': evidence[:40], 'families': family_probabilities or {}, 'brands': brand_probabilities or {},
            'reason': 'text_and_visual_agree' if accepted else 'ocr_text_not_clear' if agreed and policy['enabled'] else 'unreadable_or_conflicting',
            'confidence': 'medium' if accepted else 'low'}

plan = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261126-12100-fix/split-plan.json', encoding='utf-8'))
rows = [r for r in plan['rows'] if r.get('split') in ('validation', 'test', 'holdout2')]
def setname(r):
    if r['split'] in ('validation', 'holdout2'): return r['split']
    if r['origin'] == 'new': return 'newClassTest'
    return 'approvedReferenceDiagnostic' if r.get('libraryReference') else 'fixedComparisonTest'
rec_ = common.Recognizer(); out = []
for i, r in enumerate(rows):
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    rec = {'set': setname(r), 'path': r['path'], 'label': r['label'], 'sha256': r['sha256'],
           'category': '盒裝' if os.sep + '盒裝' + os.sep in r['path'] else '散片'}
    for arm, fn in (('C', decide_c), ('D', decide_d)):
        common.decide = fn
        t = time.monotonic(); res = rec_.recognize(im.copy())
        rec[arm] = {'accepted': res['accepted'], 'label': res.get('label'), 'reason': res.get('reason'), 'codes': res.get('codes'), 'seconds': round(time.monotonic() - t, 2)}
    common.decide = original
    out.append(rec)
    if i % 25 == 0: print(f'{i}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'cd-results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done', len(out))
