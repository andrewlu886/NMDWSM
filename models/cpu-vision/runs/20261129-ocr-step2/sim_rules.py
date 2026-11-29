# Offline estimate of rule-level levers from B4b stored readings (no OCR rerun). Final decision = decide_v3 over all
# stored readings (full image + focused crops), as in Recognizer.recognize. Region gating is approximated.
import sys, json, re, collections
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import common, text_v3
meta = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/metadata.json', encoding='utf-8'))
labels, policy = meta['labels'], meta['policy']
official = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/official-sku-codes.json')
rows = json.load(open('../20261129-rule-b4b/b4-raw.json', encoding='utf-8'))
cpu = lambda a: re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', a, re.I)
def gemma(a):
    m = re.search(r'(?:^|\n)\s*Model\s*:\s*([^\n]+)', a, re.I)
    if not m: return None
    c = lambda v: re.sub(r'[^A-Z0-9]', '', re.sub(r'INTEL|AMD|CORE|RYZEN', '', v.upper()))
    return next((l for l in labels if c(common.canonical(l)) == c(m[1])), None)
def key(r):
    if r['set'] == 'holdout5:main': return 'h5:' + r['bucket']
    if r['set'] == 'holdout4' and r.get('decision') == 'borderline': return 'h4-borderline'
    return r['set']
def variant(r, minimum, veto):
    res = r['result']
    if not cpu(r['analysis']): return None
    lines = [(x['text'], x['confidence']) for x in res['readings']]
    probs = None
    printed, _ = common.text_matches(lines, labels, minimum)
    raw, _ = common.text_matches(lines, labels, 0)
    coded = text_v3.read_codes(lines, official, max(.6, minimum)); skus = set(coded.values())
    if len(printed) > 1 or len(skus) > 1: return None
    if printed and skus and printed[0] not in skus: return None
    if raw and set(raw) != set(printed) and not (not printed and skus and set(raw) <= skus): return None
    sku = printed[0] if printed else next(iter(skus), None)
    if not sku or sku not in labels: return None
    cands = [c['model'] for c in res['candidates'][:policy['topK']]]
    fam = res.get('families') or {}; br = res.get('brands') or {}
    agreed = sku in cands
    if fam and policy.get('allowFamily'):
        t = max(fam, key=fam.get); agreed |= t == common.family(sku) and fam[t] >= policy['familyMinProbability']
    if br and policy.get('allowBrand'):
        t = max(br, key=br.get); agreed |= t == common.brand(sku) and br[t] >= policy['brandMinProbability']
    agreed |= bool(printed) and bool(skus)
    if veto == 'gemma': agreed |= gemma(r['analysis']) == sku
    if veto == 'none': agreed = True
    if not agreed: return None
    g = gemma(r['analysis'])
    # site: a different Gemma model makes a conflict
    if g and g != sku: return None
    return common.canonical(sku)
out = {}
for minimum in (.6, .5, .4):
    for veto in ('classifier', 'gemma', 'none'):
        s = collections.defaultdict(lambda: [0, 0, 0])
        for r in rows:
            k = key(r); a = variant(r, minimum, veto); s[k][0] += 1
            truth = None if r['set'].startswith('holdout5:') and r['set'] != 'holdout5:main' else r.get('truth')
            if a: s[k][1 if a == truth else 2] += 1
        out[f'{minimum}/{veto}'] = dict(s)
        print(minimum, veto, {k: f'{v[1]}/{v[2]}' for k, v in sorted(s.items())})
json.dump(out, open('sim_rules.json', 'w'), indent=1)
