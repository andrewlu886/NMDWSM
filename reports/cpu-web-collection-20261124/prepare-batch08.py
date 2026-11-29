import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch08-fetch-results-audited.json')
notes={
'b8f08781fe':({'model':'i9-14900KS','sSpec':'SRN7R','fpo':'L350E654','serial':'M3KN425401020'},[60,355,680,630],'candidate; package label below 400px short side but text readable at native size; please independently check serial'),
'ec9c4c1f73':({'model':'i5-13600KF','sSpec':'SRMBE','fpo':'X309F870'},[480,385,865,775],'quality uncertain; CPU about 300px, FPO last character weak; do not pass unless unambiguous'),
'2f51d11552':({'model':'i7-14700','sSpec':'SRN40','fpo':'L432G103'},[1380,795,1870,1335],'candidate; native image 3229x3043, CPU about 400px; small on whole-photo preview but text clear at native size'),
}
for r in rows:
    reading,crop,note=notes[r['sha256'][:10]]
    r.update(reading=reading,suggestedCropBoxXYXY=crop,cropNeeded=True,codexAssessment=note)
    r['suggestedEntityGroup']='web20261124:'+r['model']+':'+(reading.get('serial') or reading['fpo'])
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch08-visual-request.json',rows)
