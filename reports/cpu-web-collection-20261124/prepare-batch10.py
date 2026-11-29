import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch10-fetch-results-audited.json')
notes={
'b934ae0443':({'model':'Ultra 7 270K Plus','sSpec':'SA4V6','fpo':'L601L426'},[520,505,995,1070]),
'fe0db00ddf':({'model':'i5-13600KF','sSpec':'SRMBE','fpo':'X329N021'},[520,530,1025,1130]),
'46418d7698':({'model':'i7-14700F','sSpec':'SRN3Z','fpo':'X416L577'},[465,195,1105,945]),
}
for r in rows:
    reading,crop=notes[r['sha256'][:10]]
    r.update(reading=reading,suggestedCropBoxXYXY=crop,cropNeeded=True,codexAssessment='actual used unit with readable identifying text; crop needed to exclude green store logo below CPU; please verify quality and legacy FPO')
    r['suggestedEntityGroup']='web20261124:'+r['model']+':'+reading['fpo']
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch10-visual-request.json',rows)
