import collect6 as c
from pathlib import Path
import hashlib
old=c.RUN.parent/'20261128-holdout5-collection/download-cache/h5b04-065-i01_755cb09619.jpg'
receipt=c.read(c.RUN.parent/'20261128-holdout5-collection/download-records/h5b04-065-i01.json')
out={'oldPath':str(old),'oldSha256':c.sha(old),'sourceUrl':receipt['sourceUrl'],'imageUrl':receipt['imageUrl'],'purpose':'Read-only recovery of a historical failed-download reference; never a candidate; old file untouched.'}
try:
 b,u,ct,status=c.get(receipt['imageUrl']);dest=c.RUN/'reference-recovery';dest.mkdir(exist_ok=True)
 p=dest/('h5b04-065-refetch_'+hashlib.sha256(b).hexdigest()[:10]+'.jpg')
 with p.open('xb') as f:f.write(b)
 out.update(newPath=str(p),newSha256=c.sha(p),sameBytes=b==old.read_bytes(),oldIsPrefixOfNew=b.startswith(old.read_bytes()))
 try:
  fp,t=c.fp(p);out.update(strictDecodePassed=True,fingerprint=fp)
 except Exception as e:out.update(strictDecodePassed=False,decodeError=str(e))
except Exception as e:out['fetchError']=str(e)
c.save(c.RUN/'reference-recovery-attempt.json',out);print(out,flush=True)
