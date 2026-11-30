# Single final run on frozen holdout7: the website CPU flow, Gemma 3 4B (website HARDWARE_PROMPT, same options) ->
# common.Recognizer with the shipped metadata.json policy (t50g + small-text retry + gated box-rotation retry). Checkpoints every 25 images and resumes.
import sys, json, os, re
RUN = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261127-gemma-assist-test')
import torch; torch.set_num_threads(8)
from PIL import Image, ImageOps
import common
import run_w as w

frozen = json.load(open(os.path.join(RUN, 'holdout7-frozen.json'), encoding='utf-8'))
cache_p = os.path.join(RUN, 'gemma-cache.json')
cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
out_p = os.path.join(RUN, 'raw-final.json')
partial_p = out_p + '.partial'
out = json.load(open(partial_p, encoding='utf-8')) if os.path.exists(partial_p) else []
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
policy = rec_.metadata['policy']
assert policy.get('ruleBMinConfidence') == 0.5 and policy.get('gemmaCorroborates') is True and policy.get('smallTextRetryBelowPx') == 20 and policy.get('rotationRetry') == 'boxes' and policy.get('rotationRetryGate') is True and policy.get('rotationRetryMaxBoxes') == 30 and policy.get('rotationRetryMaxElapsedSec') == 7, policy
items = frozen['items']
for i in range(len(out), len(items)):
    it = items[i]
    with Image.open(it['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    if it['sha256'] not in cache:
        cache[it['sha256']] = w.gemma(im)
    analysis = cache[it['sha256']]
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
    res = rec_.recognize(im, analysis[:2000] if is_cpu else '')
    out.append(dict(it, truth=w.canon_label(it['label']) if it['label'] else None, analysis=analysis, gemmaSaysCpu=is_cpu, result=res))
    if (i + 1) % 25 == 0:
        json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
        json.dump(out, open(partial_p, 'w', encoding='utf-8'), ensure_ascii=False)
        print(f'{i + 1}/{len(items)}', flush=True)
json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
json.dump(out, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out), 'gemma errors', sum(v.startswith('ERROR') for v in cache.values()), flush=True)
