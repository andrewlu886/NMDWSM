# Run the website CPU flow on the frozen holdout4 + distractors: Gemma 3 4B (website HARDWARE_PROMPT, same options)
# -> live common.Recognizer (rule B via official-sku-codes.json) with the Gemma observation. site_check.js then applies
# the website's own buildCpuRecognition to these raw results.
import sys, json, os, re
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261127-gemma-assist-test')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common
import run_w as w

RUN = os.path.dirname(os.path.abspath(__file__))
frozen = json.load(open(os.path.join(RUN, 'holdout4-frozen.json'), encoding='utf-8'))
items = [dict(x, set='holdout4') for x in frozen['primary']] + [dict(x, set='distractor') for x in frozen['distractors']]
cache_p = os.path.join(RUN, 'gemma-cache.json')
cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
out = []
for i, it in enumerate(items):
    with Image.open(it['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    if it['sha256'] not in cache:
        cache[it['sha256']] = w.gemma(im)
    analysis = cache[it['sha256']]
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
    res = rec_.recognize(im, analysis[:2000] if is_cpu else '')
    verdict, method, gm = w.website_verdict(analysis, res) if is_cpu else (None, None, None)
    out.append(dict(it, truth=w.canon_label(it['label']) if it['label'] else None, analysis=analysis, gemmaSaysCpu=is_cpu,
                    gemmaModel=gm, pyVerdict=verdict, pyMethod=method, result=res))
    if i % 25 == 0:
        print(f'{i}/{len(items)}', flush=True)
        json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
json.dump(out, open(os.path.join(RUN, 'raw-results.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out), 'gemma errors', sum(v.startswith('ERROR') for v in cache.values()))
