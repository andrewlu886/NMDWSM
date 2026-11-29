# Rule B2 = B + (1) one OCR gap allowed inside an AMD OPN, (2) a confident official code answers when every weak
# model read agrees with it. Re-runs the live recognizer on the frozen holdout4 + distractors and on the earlier
# fixed test + blind set, reusing each run's cached Gemma analysis so only the rule changes.
import sys, json, os, re
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261127-gemma-assist-test')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common
import run_w as w

RUNS = 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/'
RUN = os.path.dirname(os.path.abspath(__file__))
h4 = json.load(open(RUNS + '20261128-holdout4-eval/raw-results.json', encoding='utf-8'))
old = json.load(open(RUNS + '20261127-gemma-assist-test/live-results.json', encoding='utf-8'))
rows = [dict(r, baseline=None) for r in h4]
for r in old:
    rows.append({'id': r['sha256'][:12], 'set': 'fixedTest' if r['set'] == 'fixedComparisonTest' else f"blind-{r['class']}",
                 'path': r['path'], 'sha256': r['sha256'], 'truth': r['truth'], 'analysis': r['analysis'], 'result': r['result']})
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
ROOT = 'C:/Users/leo20/Desktop/新增資料夾 (2)\\'


def locate(p):
    # Blind-set paths predate the 2026-11-27 move of the collection under cpu\.
    if os.path.exists(p) or not p.startswith(ROOT):
        return p
    return ROOT + 'cpu\\' + p[len(ROOT):]


for r in rows:
    r['path'] = locate(r['path'])
missing = [r['path'] for r in rows if not os.path.exists(r['path'])]
assert not missing, missing[:3]
out = []
for i, r in enumerate(rows):
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    analysis = r['analysis']
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
    res = rec_.recognize(im, analysis[:2000] if is_cpu else '')
    out.append({k: r.get(k) for k in ('id', 'set', 'path', 'sha256', 'truth', 'analysis', 'source', 'category', 'decision', 'unitGroup')}
               | {'baselineResult': r['result'], 'result': res})
    if i % 50 == 0:
        print(f'{i}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'b2-raw.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out))
