import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new
rows=read(OUT/'batch13-fetch-results-audited.json')
for r in rows:
    if r['sha256'].startswith('9c1aa1ea5b'):
        r['codexAssessment']='reject-by-codex: label only about 230x140px, serial line too small to read uniquely; listing also cooler-only, no CPU contents claim'
        r['reading']={'model':'R5-5500','serial':None}
    else:
        r['codexAssessment']='reject-by-codex: after initial HTTP-200 download, browser verification reached Shopee verify/traffic/error; source page is not directly accessible; no login or challenge attempted, retained original excluded'
        r['reading']={'model':'R5-5500','opn':'100-000000457','batch':'2210SUS','serial':'9JY8244U20479'}
        r['sourceAccessBlocked']=True
        r['imageToPageMatchVerified']=False
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch13-visual-request.json',rows)
