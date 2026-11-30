"""Streaming public originals/fingerprint records, no recognition."""
import collect7 as c
from concurrent.futures import ThreadPoolExecutor,as_completed
import io,hashlib,sys,time
refs=c.read(c.RUN/'reference-fingerprints-v2.json');rt=c.np.load(c.RUN/'reference-thumbs-v2.npz')['thumbs'];used=set(c.read(c.RUN/'used-source-keys.json'))
cache=c.RUN/'download-cache';cache.mkdir(exist_ok=True);records=c.RUN/'download-records-v2';records.mkdir(exist_ok=True)
def one(r):
 try:
  assert c.key(r['sourceUrl']) not in used,'Used source'
  assert r.get('sourcePageVerified') and r.get('imageToPageMatchVerified'),'Missing public association'
  b,final,ct,code=c.get(r['imageUrl']);s=hashlib.sha256(b).hexdigest()
  with c.Image.open(io.BytesIO(b)) as raw:fmt=raw.format;size=list(raw.size);raw.verify()
  ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[fmt];assert min(size)>=250,'Small image'
  p=cache/(r['id']+'_'+s[:10]+ext)
  with p.open('xb') as f:f.write(b)
  h,t=c.fp(p);hits=[]
  for j,old in enumerate(refs):
   dist=(int(h['dHash'],16)^int(old['dHash'],16)).bit_count();mae=float(c.np.abs(t-rt[j]).mean()) if dist<=8 else None
   if s==old['sha256'] or h['pixelHash']==old['pixelHash'] or (dist<=8 and mae<18):hits.append({'path':old['path'],'label':old.get('label'),'sha256':old['sha256'],'dHashDistance':dist,'rgb24Mae':mae,'scopes':old['scopes']})
  result={**r,**h,'cachePath':str(p),'fetchStatus':'downloaded-original','finalImageUrl':final,'dedup':{'referencesCompared':len(refs),'matches':hits},'reencoded':False}
 except Exception as e:result={**r,'fetchStatus':'not-collected','error':str(e)}
 c.save(records/(r['id']+'.json'),result)
 return result
rows=c.read(sys.argv[1]);by={}
with ThreadPoolExecutor(max_workers=4) as pool:
 for n,f in enumerate(as_completed([pool.submit(one,r) for r in rows]),1):
  r=f.result();by[r['id']]=r
  if n%20==0:print('completed',n,'/',len(rows),'downloaded',sum(x['fetchStatus']=='downloaded-original' for x in by.values()),flush=True)
c.save(sys.argv[2],[by[r['id']] for r in rows]);c.logblocked()
print('finished',len(by),'downloaded',sum(r['fetchStatus']=='downloaded-original' for r in by.values()),flush=True)
