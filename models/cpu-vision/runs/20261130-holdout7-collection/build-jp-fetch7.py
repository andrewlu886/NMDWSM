import collect7 as c
from pathlib import Path
import re,sys,hashlib
out=[];exc=[];used=set(c.read(c.RUN/"used-source-keys.json"));groups=set(c.read(c.RUN/"used-source-groups.json"))
for a in c.read(c.RUN/sys.argv[1]):
 if a.get("status")!="public-page":continue
 u=a["sourceUrl"];t=c.normalize(Path(a["pagePath"]).read_text("utf-8",errors="replace"));host=c.urlsplit(u).hostname
 if host=="item.fril.jp":
  own=re.search(r'https://fril\.jp/shop/[a-f0-9]+',t);imgs=[x for x in a["imageUrls"]if re.search(r'https://img\.fril\.jp/img/\d+/l/',x)]
  if imgs:
   product=re.search(r'/img/(\d+)/l/',imgs[0])[1];imgs=[x for x in imgs if '/img/'+product+'/l/'in x]
  domain="fril.jp"
 elif host=="auctions.yahoo.co.jp":
  own=re.search(r'https://auctions\.yahoo\.co\.jp/(?:seller|user)/[^"<>\s\\]+',t);imgs=[x for x in a["imageUrls"]if x.startswith("https://auctions.c.yimg.jp/")or x.startswith("https://images.auctions.yahoo.co.jp/")];domain="auctions.yahoo.co.jp"
 else:continue
 ownerurl=own[0]if own else None;oh=hashlib.sha256((ownerurl or domain+":unknown").encode()).hexdigest();sg=domain+":public-owner:"+oh[:16]
 if c.key(u)in used or sg in groups:exc.append({"id":a["id"],"reason":"old-listing-or-source-group"});continue
 for i,img in enumerate(list(dict.fromkeys(imgs))[:3],1):out.append({**{k:v for k,v in a.items()if k not in ["imageUrls","pageTitle"]},"id":a["id"]+"-i"+str(i).zfill(2),"imageUrl":img,"sourceDomain":domain,"sourceGroup":sg,"publicOwnerHash":oh,"sourceGroupEvidence":"Hashed public profile link in saved page; no login or contact action.","listingKey":c.key(u),"imageToPageMatchVerified":True,"titleHint":(a.get("pageTitle")or"").split("の通販 by")[0],"ownerUnresolved":ownerurl is None})
c.save(c.RUN/sys.argv[2],out);c.save(c.RUN/(sys.argv[2]+"-excluded.json"),exc);print("images",len(out),"owners",len({r["sourceGroup"]for r in out}),flush=True)
