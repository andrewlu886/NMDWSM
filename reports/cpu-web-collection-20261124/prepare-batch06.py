import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch06-fetch-results-audited.json')
for r in rows:
    if r['model']=='i5-14500':
        r['reading']={'model':'i5-14500','sSpec':'SRN3T','fpo':'X328N709'}
        r['codexAssessment']='candidate; readable full-resolution top photo, fingers do not cover text; please check legacy FPO'
        r['suggestedEntityGroup']='web20261124:i5-14500:X328N709'
        r['suggestedCropBoxXYXY']=[745,320,1545,1240]
    else:
        r['codexAssessment']='reject-by-codex: packaging front only; no readable package serial label or box window'
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch06-visual-request.json',rows)
