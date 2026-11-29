"""Stage public gallery bytes using the successful source discovery already recorded."""
import hashlib
import io
import json
from pathlib import Path
from PIL import Image
from codex_collect import OUT, ARCHIVE, get, read, save, sha, fp

discovery = next(r for r in read(OUT/'codex-discovery08.json') if r['model']=='i9-12900KS')
assert discovery['status']=='public-page'
prior = {r['imageUrl']: r for r in read(OUT/'codex-fetch12.json')}
rows=[]
for url in discovery['images']:
    earlier = prior[url]
    data, final, content_type = get(url)
    h=hashlib.sha256(data).hexdigest()
    assert h==earlier['accessChecks']['imageUrlCheck']['sha256']
    im=Image.open(io.BytesIO(data)); fmt,size=im.format,im.size; im.verify()
    assert fmt=='JPEG'
    folder=ARCHIVE/'i9-12900KS'/'盒裝'
    p=folder/('codex_20261125_i9-12900KS_'+h[:10]+'.jpg')
    with p.open('xb') as f: f.write(data)
    assert sha(p)==h
    row={'id':'codex20261125:i9-12900KS:'+h[:10], 'model':'i9-12900KS','appearance':'boxed',
         'sourceUrl':discovery['sourceUrl'],'imageUrl':url,'path':str(p),'sha256':h,'size':list(size),
         'originalFormat':fmt,'downloadedBytes':len(data),'reencoded':False,
         'sourcePageAccessVerified':True,'imageToPageMatchVerified':True,
         'sourcePageEvidence':{'file':str(OUT/'codex-discovery08.json'), 'pageSha256':discovery['pageSha256'],
             'status':'public-page-200-before-rate-limit','imageUrlSeenInHtml':True,
             'laterSourcePageStatus':429, 'note':'No page retry, login, proxy, or challenge workaround; ordinary public image GET'},
         'accessChecks':earlier['accessChecks'],'sourceDownloadedOriginalConfirmedByUser':False,
         'trainable':False,'split':None,'independentUnitVerified':False,'claudeVerdict':'pending',
         'codexVerdict':'pending-visual-review','fetchStatus':'saved-original','fingerprint':fp(p)[0]}
    save(folder.parent/('codex_pending_20261125_'+h[:10]+'.json'),row)
    rows.append(row)
save(OUT/'codex-fetch13.json', rows)
print(json.dumps([{'sha256':r['sha256'],'path':r['path']} for r in rows],ensure_ascii=True))
