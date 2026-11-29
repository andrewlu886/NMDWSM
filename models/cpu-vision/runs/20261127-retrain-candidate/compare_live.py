# Website-pipeline comparison: live vs candidate Recognizer on the same frozen held-out images.
import sys, json, time, io, os, types
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common
RUN = os.path.dirname(os.path.abspath(__file__))
plan = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261126-12100-fix/split-plan.json', encoding='utf-8'))
rows = [r for r in plan['rows'] if r.get('split') in ('test', 'holdout2')]
def setname(r):
    if r['split'] == 'holdout2': return 'holdout2'
    if r['origin'] == 'new': return 'newClassTest'
    return 'approvedReferenceDiagnostic' if r.get('libraryReference') else 'fixedComparisonTest'
live = common.Recognizer()
cand = common.Recognizer.__new__(common.Recognizer)
# candidate: same construction but from the run dir; its metadata has no evaluation.test key, so add one for the return field only
meta = json.load(open(os.path.join(RUN, 'metadata.json'), encoding='utf-8'))
meta.setdefault('evaluation', {}).setdefault('test', {'fusion': meta['evaluation'].get('fixedComparisonTest', {}).get('fusion')})
json.dump(meta, open(os.path.join(RUN, 'metadata-compare.json'), 'w', encoding='utf-8'))
import shutil, tempfile
tmp = tempfile.mkdtemp(dir=RUN)
for f in ('model.pt',): shutil.copy(os.path.join(RUN, f), tmp)
shutil.copy(os.path.join(RUN, 'metadata-compare.json'), os.path.join(tmp, 'metadata.json'))
os.symlink(os.path.join(RUN, 'ocr'), os.path.join(tmp, 'ocr'), target_is_directory=True) if False else shutil.copytree(os.path.join(RUN, 'ocr'), os.path.join(tmp, 'ocr'))
cand = common.Recognizer(tmp)
out = []
for i, r in enumerate(rows):
    with Image.open(r['path']) as im:
        im = ImageOps.exif_transpose(im).convert('RGB')
    rec = {'set': setname(r), 'path': r['path'], 'label': r['label'], 'category': '盒裝' if os.sep + '盒裝' + os.sep in r['path'] else '散片', 'sha256': r['sha256']}
    for name, m in (('live', live), ('candidate', cand)):
        t = time.monotonic()
        if name == 'live' and r['label'] not in m.metadata['labels']:
            rec[name] = {'supported': False}; continue
        res = m.recognize(im.copy())
        rec[name] = {'supported': True, 'accepted': res['accepted'], 'label': res.get('label'), 'reason': res.get('reason'),
                     'top1': res['candidates'][0]['model'] if res.get('candidates') else None, 'seconds': round(time.monotonic() - t, 2)}
    out.append(rec)
    if i % 20 == 0: print(f'{i}/{len(rows)}', flush=True)
json.dump(out, open(os.path.join(RUN, 'compare-live-pipeline.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
shutil.rmtree(tmp)
print('done', len(out))
