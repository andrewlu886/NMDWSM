# E = untrained local Gemma (gemma3:4b via Ollama) as the text reader + official code check (decide_v3),
# with the same live visual model and policy. Gemma never sees file names, labels, OCR or the code table.
# Line confidence: clear=0.9, partial=0.5 (below the 0.6 floor, so partial lines never count), unreadable dropped.
import sys, json, time, os, hashlib
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(2)
from PIL import Image, ImageOps
import common, text_v3, gemma_transcribe as gt
RUN = os.path.dirname(os.path.abspath(__file__))
table = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json')
rec_ = common.Recognizer(); meta = rec_.metadata
cache_path = os.path.join(RUN, 'gemma-cache.json')
cache = json.load(open(cache_path, encoding='utf-8')) if os.path.exists(cache_path) else {}
plan = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261126-12100-fix/split-plan.json', encoding='utf-8'))
rows = [r for r in plan['rows'] if r.get('split') in ('validation', 'test', 'holdout2')]
def setname(r):
    if r['split'] in ('validation', 'holdout2'): return r['split']
    if r['origin'] == 'new': return 'newClassTest'
    return 'approvedReferenceDiagnostic' if r.get('libraryReference') else 'fixedComparisonTest'
CONF = {'clear': 0.9, 'partial': 0.5}
out = []
for i, r in enumerate(rows):
    key = r['sha256'] + ':' + gt.PROMPT_HASH
    if key not in cache:
        cache[key] = gt.transcribe(r['path'])
        if i % 10 == 0: json.dump(cache, open(cache_path, 'w', encoding='utf-8'), ensure_ascii=False)
    g = cache[key]
    lines = [(l['text'], CONF[l['legibility']]) for l in g['lines'] if l['legibility'] in CONF] if gt.valid(g) else []
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    with torch.inference_mode():
        f = rec_.net(common.image_tensor(im).unsqueeze(0))
        p = (rec_.head(f) / meta['temperature']).softmax(1)[0].numpy()
        fam = dict(zip(meta['families'], map(float, (rec_.family_head(f) / meta['familyTemperature']).softmax(1)[0].numpy())))
        br = dict(zip(meta['brands'], map(float, (rec_.brand_head(f) / meta['brandTemperature']).softmax(1)[0].numpy())))
    res = text_v3.decide_v3(p, meta['labels'], lines, meta['policy'], table, fam, br)
    out.append({'set': setname(r), 'path': r['path'], 'label': r['label'], 'sha256': r['sha256'],
                'category': '盒裝' if os.sep + '盒裝' + os.sep in r['path'] else '散片',
                'E': {'accepted': res['accepted'], 'label': res.get('label'), 'reason': res['reason'], 'codes': res.get('codes'),
                      'gemmaStatus': g['status'], 'gemmaMs': g['elapsedMs'], 'lines': [l['text'] for l in g['lines']][:20]}})
    if i % 25 == 0: print(f'{i}/{len(rows)}', flush=True)
json.dump(cache, open(cache_path, 'w', encoding='utf-8'), ensure_ascii=False)
json.dump(out, open(os.path.join(RUN, 'e-results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done', len(out))
