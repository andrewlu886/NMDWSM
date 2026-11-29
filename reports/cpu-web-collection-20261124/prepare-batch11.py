import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch11-fetch-results-audited.json')
notes={
'a63b486e22':({'model':'i5-13600KF','sSpec':'SRMBE','fpo':'L305D930'},[550,315,1065,930],'candidate; different from known legacy and preceding X329N021; crop excludes store logo'),
'2a23d8e45f':({'model':'i9-14900F','sSpec':'SRN3W','fpo':'X431N182'},[485,415,965,980],'candidate; actual used unit correct S-spec, crop excludes store logo; please compare old FPO'),
'701f4e863f':({'model':'R5-5500','serial':None,'serialTentative':'9MV7872X50192'},[365,450,1190,1145],'serial quality uncertain: model and label clear but serial soft; do not pass unless Claude can read all characters unambiguously'),
}
for r in rows:
    reading,crop,note=notes[r['sha256'][:10]]
    r.update(reading=reading,suggestedCropBoxXYXY=crop,cropNeeded=True,codexAssessment=note)
    if reading.get('fpo'):r['suggestedEntityGroup']='web20261124:'+r['model']+':'+reading['fpo']
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch11-visual-request.json',rows)
