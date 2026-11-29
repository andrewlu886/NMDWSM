# Step 2 harness: re-runs the live Recognizer on all 938 B4b evaluation rows (cached Gemma analyses) with a named
# policy variant. EasyOCR calls are cached on disk by input-array hash, so rule-only variants rerun in minutes.
# usage: run.py VARIANT SHARD NSHARDS
import sys, json, os, re, hashlib, pickle
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
import numpy as np
from PIL import Image, ImageOps
import common
VARIANTS = {
    'base': {},
    'default': {},  # metadata.json policy as shipped (t50g adopted)
    't55': {'ruleBMinConfidence': 0.55},
    't55g': {'ruleBMinConfidence': 0.55, 'gemmaCorroborates': True},
    't50': {'ruleBMinConfidence': 0.5},
    't40': {'ruleBMinConfidence': 0.4},
    'g': {'gemmaCorroborates': True},
    't50g': {'ruleBMinConfidence': 0.5, 'gemmaCorroborates': True},
    't40g': {'ruleBMinConfidence': 0.4, 'gemmaCorroborates': True},
}
variant, shard, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
RUN = os.path.dirname(os.path.abspath(__file__)); CACHE = os.path.join(RUN, 'ocr-cache'); os.makedirs(CACHE, exist_ok=True)
rows = json.load(open(os.path.join(RUN, '../20261129-rule-b4b/b4-raw.json'), encoding='utf-8'))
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
    out = real(a, **kw); pickle.dump(out, open(p + '.tmp', 'wb')); os.replace(p + '.tmp', p); return out
rec.reader.readtext = cached
out_p = os.path.join(RUN, f'raw-{variant}-{shard}.json')
out = []
for i, r in enumerate(rows):
    if i % n != shard: continue
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', r['analysis'], re.I))
    keep = {k: r[k] for k in ('id', 'set', 'truth', 'analysis', 'decision', 'bucket', 'stratum', 'source') if k in r}
    out.append(dict(keep, result=rec.recognize(im, r['analysis'][:2000] if is_cpu else '')))
    if len(out) % 25 == 0: print(variant, shard, len(out), flush=True)
json.dump(out, open(out_p, 'w', encoding='utf-8'), ensure_ascii=False)
print('done', variant, shard, len(out), flush=True)
