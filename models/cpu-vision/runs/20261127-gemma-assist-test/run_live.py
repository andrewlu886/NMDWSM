# After wiring rule B into common.Recognizer: run the live recognizer (no monkeypatch) on the same 332 images with
# the cached Gemma analyses, and save the raw worker results for the website JS check (site_check.js).
import sys, json, os, re
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common
import run_w as w

items = {(r['set'], r['sha256']): r for r in json.load(open(os.path.join(w.RUN, 'w-results.json'), encoding='utf-8'))}
cache = json.load(open(os.path.join(w.RUN, 'gemma-analysis-cache.json'), encoding='utf-8'))
rec_ = common.Recognizer()
assert rec_.official is not None and len(rec_.official) == 202
out = []
for i, ((group, sha), r) in enumerate(items.items()):
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    analysis = cache[sha]
    is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
    res = rec_.recognize(im, analysis[:2000] if is_cpu else '')
    verified, method, _ = w.website_verdict(analysis, res) if is_cpu else (None, None, None)
    out.append({'set': group, 'class': r['class'], 'sha256': sha, 'path': r['path'], 'truth': r['truth'], 'analysis': analysis,
                'pyVerdict': verified, 'pyMethod': method, 'expected': r['W_B_gemma']['model'], 'result': res})
    if i % 50 == 0:
        print(f'{i}/{len(items)}', flush=True)
json.dump(out, open(os.path.join(w.RUN, 'live-results.json'), 'w', encoding='utf-8'), ensure_ascii=False)
print('done', len(out), 'mismatch_vs_experiment', sum(o['pyVerdict'] != o['expected'] for o in out))
