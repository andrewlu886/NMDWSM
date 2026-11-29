# Rule B4b = B4 + strict end for corrected suffixes + code-line region when model reads agree with the code.
# Rule B4 = B3 + fixed OCR confusions in common.text_matches (X3D read as X30/XJD/..., G suffix read as 6,
# Intel family letter read as 1/{/|/!, Ultra numbers printed without 'Ultra n'). Re-runs the live recognizer on
# every evaluation set with cached Gemma analyses: holdout4 + distractors + fixed test + blind (rule-b3 rows) and
# holdout5 (holdout5-eval raw-b3 rows). Checkpoints every 25 images and resumes from b4-partial.json.
import sys, json, os, re
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common

RUNS = 'C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/'
RUN = os.path.dirname(os.path.abspath(__file__))
rows = [dict(r, set=r['set'], before=r['result']) for r in json.load(open(RUNS + '20261128-rule-b3/b3-raw.json', encoding='utf-8'))]
rows += [dict(r, set='holdout5:' + r['stratum'], before=r['result'])
         for r in json.load(open(RUNS + '20261128-holdout5-eval/raw-b3.json', encoding='utf-8'))]
partial_p = os.path.join(RUN, 'b4-partial.json')
out = json.load(open(partial_p, encoding='utf-8')) if os.path.exists(partial_p) else []
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
for i in range(len(out), len(rows)):
    r = rows[i]
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', r['analysis'], re.I))
    keep = {k: r[k] for k in ('id', 'set', 'path', 'sha256', 'truth', 'analysis', 'decision', 'bucket', 'stratum', 'source', 'kind') if k in r}
    out.append(dict(keep, before=r['before'], result=rec_.recognize(im, r['analysis'][:2000] if is_cpu else '')))
    if (i + 1) % 25 == 0:
        json.dump(out, open(partial_p, 'w', encoding='utf-8'), ensure_ascii=False)
        print(f'{i + 1}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'b4-raw.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out), flush=True)
