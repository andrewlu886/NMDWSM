import collect7 as c
import sys,re,hashlib
from pathlib import Path
old=c.read(c.RUN/"fetch-input-05.json");by={}
for x in old:by.setdefault(x["sourceUrl"],[]).append(x)
valid=[];fresh=[];rejected=[]
for u,rs in by.items():
 p=Path(rs[0]["pagePath"]);t=c.normalize(p.read_text("utf-8",errors="replace"));imgs=list(dict.fromkeys(re.findall(r'data-imgsrc="(https://img\.kleinanzeigen\.de/api/v1/prod-ads/images/[^"<>]+\?rule=\$_59\.AUTO)"',t)));assets={x.split("?")[0]for x in imgs}
 for x in rs:
  if x["imageUrl"].split("?")[0]in assets:valid.append({**x,"galleryOwnershipVerified":True,"galleryOwnershipEvidence":"Exact asset id is in this listing's data-imgsrc=$_59.AUTO gallery, not recommendation tiles."})
  else:rejected.append({"id":x["id"],"reason":"recommendation-image-not-owned-by-current-listing","sourceUrl":u})
 for i,img in enumerate(imgs[:3],1):
  match=next((x for x in valid if x["sourceUrl"]==u and x["imageUrl"].split("?")[0]==img.split("?")[0]),None)
  if match:
   if not list((c.RUN/"download-cache").glob(match["id"]+"_*")):fresh.append(match)
  else:
   fresh.append({**rs[0],"id":rs[0]["id"].split("-i")[0]+"-g"+str(i).zfill(2),"imageUrl":img,"galleryOwnershipVerified":True,"galleryOwnershipEvidence":"Current listing gallery data-imgsrc attribute."})
c.save(c.RUN/"klein-gallery-ownership-audit.json",{"validExistingMetadata":valid,"excluded":rejected,"newDownloads":len(fresh)});c.save(c.RUN/"fetch-input-05v2.json",fresh);print("valid",len(valid),"not-current-gallery",len(rejected),"new",len(fresh),flush=True)
