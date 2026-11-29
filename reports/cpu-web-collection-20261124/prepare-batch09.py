import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch09-fetch-results-audited.json')
for r in rows:
    if r['model']=='i5-14600K':
        r['reading']={'model':'i5-14600K','sSpec':'SRN43','fpo':'X334P426'}
        r['codexAssessment']='candidate; user review 596px photo, about 450px CPU short side, slightly soft but letters readable; different from known legacy X334P191/L334E036 and weak L337D922'
    else:
        r['reading']={'model':'i5-13600KF','sSpec':'SRMBE','fpo':'X233K601'}
        r['codexAssessment']='authenticity uncertain: catalog photo has red smudge/PCB00380; compare same base image for i5-13600K, possible altered catalog image; do not pass on legibility alone'
        r['knownLegacySameModelIdentifiers']=['L234E517','X235K048 (wrong K model legacy photo)','X413H335','X313L534']
    r['suggestedEntityGroup']='web20261124:'+r['model']+':'+r['reading']['fpo']
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch09-visual-request.json',rows)
