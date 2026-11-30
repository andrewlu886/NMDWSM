import collect7 as c
import sys,re,hashlib
from pathlib import Path
rows=c.read(c.RUN/"detail-input-05.json");used=set(c.read(c.RUN/"used-source-keys.json"));groups=set(c.read(c.RUN/"used-source-groups.json"));out=[];exc=[]
for a in rows:
 u=a["sourceUrl"];p=c.RUN/"pages"/("page-"+hashlib.sha256(u.encode()).hexdigest()[:16]+".html")
 if not p.exists():continue
 t=c.normalize(p.read_text("utf-8",errors="replace"));own=re.search(r'href="([^"<>]*s-bestandsliste[^"<>]*userId=\d+[^"<>]*)',t)
 if not own:exc.append({"id":a["id"],"reason":"public-owner-unresolved"});continue
 oh=hashlib.sha256(c.urljoin(u,own[1]).encode()).hexdigest();sg="kleinanzeigen.de:public-owner:"+oh[:16]
 if c.key(u)in used or sg in groups:exc.append({"id":a["id"],"sourceGroup":sg,"reason":"old-listing-or-source-group"});continue
 imgs=list(dict.fromkeys(re.findall(r'https://img\.kleinanzeigen\.de/api/v1/prod-ads/images/[^"<>\s\\]+',t)))
 imgs=[x for x in imgs if '$_' in x or '?rule='in x]
 seen=set();clean=[]
 for img in imgs:
  bare=img.split('?')[0]
  if bare not in seen:seen.add(bare);clean.append(img)
 for i,img in enumerate(clean[:3],1):out.append({**a,"id":a["id"]+"-i"+str(i).zfill(2),"imageUrl":img,"sourceDomain":"kleinanzeigen.de","sourceGroup":sg,"publicOwnerHash":oh,"listingKey":c.key(u),"pagePath":str(p),"pageSha256":c.sha(p),"sourcePageVerified":True,"imageToPageMatchVerified":True})
c.save(c.RUN/sys.argv[1],out);c.save(c.RUN/(sys.argv[1]+"-excluded.json"),exc);print("images",len(out),"listings",len({x["listingKey"]for x in out}),"old-owner-excluded",len(exc),flush=True)
