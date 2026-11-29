# Blind test: A (current website rules) vs B (text_v3 official codes + 0.6 clear text) on the frozen blind set.
import sys, json, time, os
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common, text_v3
RUN = os.path.dirname(os.path.abspath(__file__))
table = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json')
original = common.decide
def decide_b(*a, **k):
    r = text_v3.decide_v3(a[0], a[1], a[2], a[3], table, *(a[4:]), **k); r['textVerified'] = r['fusionEligible'] = r['accepted']; return r
items = json.load(open(os.path.join(RUN, 'blind-set-frozen.json'), encoding='utf-8'))['items']
rec_ = common.Recognizer(); out = []
for i, x in enumerate(items):
    with Image.open(x['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    row = {k: x[k] for k in ('id', 'rel', 'label', 'category', 'blindClass', 'sha256')}
    for arm, fn in (('A', original), ('B', decide_b)):
        common.decide = fn
        t = time.monotonic(); res = rec_.recognize(im.copy())
        row[arm] = {'accepted': res['accepted'], 'label': res.get('label'), 'reason': res.get('reason'), 'codes': res.get('codes'), 'seconds': round(time.monotonic() - t, 2)}
    common.decide = original
    out.append(row)
    if i % 20 == 0: print(f'{i}/{len(items)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'blind-results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
print('done', len(out))
