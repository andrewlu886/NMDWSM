# Run the website CPU flow on frozen holdout5: Gemma 3 4B (website HARDWARE_PROMPT, same options) -> common.Recognizer
# with the Gemma observation. Usage: run_eval.py b3 | b
#   b3 = current scripts/cpu_vision (rule B + OPN gap + code-backed answer + code line as label region)
#   b  = rule B baseline: text_v3_ruleb.py (pre-B2 parser and suffix gate) and no code-line region
# The Gemma analysis is cached by sha256 and shared by both runs. site_check.js scores both with the website code.
import sys, json, os, re
RUN = os.path.dirname(os.path.abspath(__file__))
RULE = sys.argv[1]
assert RULE in ('b', 'b3')
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261127-gemma-assist-test')
if RULE == 'b':
    sys.path.insert(0, RUN)
    import text_v3_ruleb
    sys.modules['text_v3'] = text_v3_ruleb
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common
import run_w as w
if RULE == 'b':
    common.Recognizer.code_region = lambda self, *a, **k: None

frozen = json.load(open(os.path.join(RUN, 'holdout5-frozen.json'), encoding='utf-8'))
cache_p = os.path.join(RUN, 'gemma-cache.json')
cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
out_p = os.path.join(RUN, f'raw-{RULE}.json')
partial_p = out_p + '.partial'
out = json.load(open(partial_p, encoding='utf-8')) if os.path.exists(partial_p) else []
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
items = frozen['items']
for i in range(len(out), len(items)):
    it = items[i]
    with Image.open(it['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    if it['sha256'] not in cache:
        assert RULE == 'b3', 'b reuses the cached Gemma analyses'
        cache[it['sha256']] = w.gemma(im)
    analysis = cache[it['sha256']]
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
    res = rec_.recognize(im, analysis[:2000] if is_cpu else '')
    out.append(dict(it, truth=w.canon_label(it['label']) if it['label'] else None, analysis=analysis, gemmaSaysCpu=is_cpu, result=res))
    if (i + 1) % 25 == 0:
        json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
        json.dump(out, open(partial_p, 'w', encoding='utf-8'), ensure_ascii=False)
        print(f'{RULE} {i + 1}/{len(items)}', flush=True)
json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
json.dump(out, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False)
print('done', RULE, len(out), 'gemma errors', sum(v.startswith('ERROR') for v in cache.values()), flush=True)
