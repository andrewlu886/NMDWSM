# Step 4 harness (rotation retry on abstentions, Codex #300 item 1). Re-runs the live Recognizer on the 938 B4b dev
# rows + holdout6 (spent after its single acceptance run, now a dev set) with cached Gemma analyses and a named policy
# variant. EasyOCR calls are cached on disk by input-array hash.  usage: run.py VARIANT SHARD NSHARDS
import sys, json, os, re, hashlib, pickle, time
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
import numpy as np
from PIL import Image, ImageOps
import common
VARIANTS = {
    'default': {},                          # shipped: t50g + small-text retry
    't50g': {'smallTextRetryBelowPx': 0},   # without small-text retry
    'rot': {'rotationRetry': True},
    'boxes': {'rotationRetry': 'boxes'},
    'final': {},                            # shipped after enabling gated, capped box-rotation retry
}
variant, shard, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
RUN = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(RUN, '../20261129-ocr-step2/ocr-cache'); os.makedirs(CACHE, exist_ok=True)
rows = json.load(open(os.path.join(RUN, '../20261129-rule-b4b/b4-raw.json'), encoding='utf-8'))
rows += [dict(r, set='holdout6:' + r['bucket']) for r in json.load(open(os.path.join(RUN, '../20261129-holdout6-eval/raw-t50g.json'), encoding='utf-8'))]
rec = common.Recognizer()
rec.metadata['policy'].update(VARIANTS[variant])
real = rec.reader.readtext
def cached(array, **kw):
    a = np.ascontiguousarray(array)
    k = hashlib.sha1(a.tobytes() + repr((a.shape, sorted(kw.items()))).encode()).hexdigest()
    p = os.path.join(CACHE, k + '.pkl')
    if os.path.exists(p):
        try: return pickle.load(open(p, 'rb'))
        except Exception: pass  # a run stopped mid-write leaves a truncated file; recompute it
    out = real(a, **kw); tmp = f'{p}.{os.getpid()}.tmp'; pickle.dump(out, open(tmp, 'wb'))
    try: os.replace(tmp, p)
    except PermissionError: os.remove(tmp)  # another shard wrote the same OCR result at the same moment
    return out
rec.reader.readtext = cached
out = []
for i, r in enumerate(rows):
    if i % n != shard: continue
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', r['analysis'], re.I))
    keep = {k: r[k] for k in ('id', 'set', 'truth', 'analysis', 'decision', 'bucket', 'stratum', 'source') if k in r}
    t = time.time(); res = rec.recognize(im, r['analysis'][:2000] if is_cpu else '')
    out.append(dict(keep, result=res, seconds=round(time.time() - t, 2)))
    if len(out) % 25 == 0: print(variant, shard, len(out), flush=True)
json.dump(out, open(os.path.join(RUN, f'raw-{variant}-{shard}.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', variant, shard, len(out), flush=True)
