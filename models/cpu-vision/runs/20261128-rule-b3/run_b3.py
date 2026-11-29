# Rule B3 = B2 + (3) a confident official code line counts as the complete label region (common.code_region)
# + (4) website: weak misreads naming no real CPU no longer contest a text-verified model (scored in compare.js).
# Same 665 images and cached Gemma analyses as 20261128-rule-b2; the baseline (rule B) results are carried over.
# Checkpoints every 25 images and resumes from b3-partial.json.
import sys, json, os, re
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common

RUN = os.path.dirname(os.path.abspath(__file__))
rows = json.load(open(os.path.join(RUN, '../20261128-rule-b2/b2-raw.json'), encoding='utf-8'))
partial_p = os.path.join(RUN, 'b3-partial.json')
out = json.load(open(partial_p, encoding='utf-8')) if os.path.exists(partial_p) else []
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
for i in range(len(out), len(rows)):
    r = rows[i]
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', r['analysis'], re.I))
    out.append({k: r[k] for k in r if k != 'result'} | {'b2Result': r['result'],
               'result': rec_.recognize(im, r['analysis'][:2000] if is_cpu else '')})
    if (i + 1) % 25 == 0:
        json.dump(out, open(partial_p, 'w', encoding='utf-8'), ensure_ascii=False)
        print(f'{i + 1}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'b3-raw.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out))
