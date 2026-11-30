# Single-process, uncached latency of recognize() on photos that trigger the gated box-rotation retry, against the
# shipped policy on the same photos. 30 triggered rows, fixed seed.
import sys, json, os, re, random, time
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
from PIL import Image, ImageOps
import common
RUN = os.path.dirname(os.path.abspath(__file__))
rows = [r for f in sorted(os.listdir(RUN)) if f.startswith('raw-default-') for r in json.load(open(os.path.join(RUN, f), encoding='utf-8'))]
cpu = lambda a: re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', a, re.I)
def gate(r):
    rd = [x for x in r['result']['readings'] if x['stage'] == 'resized-upload']
    side = any((max(p[1] for p in x['box']) - min(p[1] for p in x['box'])) > 1.3 * (max(p[0] for p in x['box']) - min(p[0] for p in x['box'])) for x in rd)
    weak = bool(rd) and sum(x['confidence'] for x in rd) / len(rd) < .5
    return cpu(r['analysis']) and not r['result']['accepted'] and (side or weak)
paths = {}
for f in ('../20261129-rule-b4b/b4-raw.json', '../20261129-holdout6-eval/raw-t50g.json'):
    for r in json.load(open(os.path.join(RUN, f), encoding='utf-8')): paths[r['id']] = r['path']
pick = random.Random(20261130).sample([r for r in rows if gate(r)], 30)
rec = common.Recognizer()
out = []
for r in pick:
    with Image.open(paths[r['id']]) as im: im = ImageOps.exif_transpose(im).convert('RGB')
    a = r['analysis'][:2000]
    policy = rec.metadata['policy']
    policy.pop('rotationRetry', None); policy.pop('rotationRetryGate', None)
    t = time.time(); rec.recognize(im, a); base = time.time() - t
    policy.update(rotationRetry='boxes', rotationRetryGate=True)
    t = time.time(); res = rec.recognize(im, a); boxes = time.time() - t
    out.append({'id': r['id'], 'size': im.size, 'shipped': round(base, 2), 'gatedBoxes': round(boxes, 2), 'accepted': res['accepted']})
    print(out[-1], flush=True)
s = sorted(x['gatedBoxes'] for x in out); b = sorted(x['shipped'] for x in out)
print('shipped p50 %.1f p95 %.1f max %.1f | gatedBoxes p50 %.1f p95 %.1f max %.1f' % (b[15], b[28], b[-1], s[15], s[28], s[-1]))
json.dump(out, open(os.path.join(RUN, 'latency.json'), 'w'), indent=1)
