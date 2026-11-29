import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch07-fetch-results-audited.json')
for r in rows:
    if r['model']=='R7-5800X3D':
        r['reading']={'model':'R7-5800X3D','opn':'100-100000651WOF','serial':'9KP7114W20331'}
        r['codexAssessment']='candidate; readable actual box label, proposed crop excludes green store stock sticker; please verify serial at native resolution'
        r['suggestedEntityGroup']='web20261124:R7-5800X3D:9KP7114W20331'
        r['suggestedCropBoxXYXY']=[1080,2280,2040,3210]
        r['cropNeeded']=True
    elif r['model']=='i9-14900F':
        r['reading']={'model':'i9-14900F','sSpec':'SRN3W','fpo':'L339E342'}
        r['codexAssessment']='reject-by-codex: formal fingerprint duplicate; cannot count as new group'
    else:
        r['codexAssessment']='reject-by-codex for boxed quota: actual image is bare CPU top only, not a label or box window'
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch07-visual-request.json',rows)
