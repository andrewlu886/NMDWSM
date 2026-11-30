import collect7 as c
import sys
refs=c.read(c.RUN/"reference-fingerprints-v2.json");ts=c.np.load(c.RUN/"reference-thumbs-v2.npz")["thumbs"];meta={}
for p in sorted(c.RUN.glob("fetch-input-*.json")):
 try:
  for x in c.read(p):
   if isinstance(x,dict)and x.get("id")and x.get("imageUrl"):meta.setdefault(x["id"],x)
 except (ValueError,TypeError):pass
out=[]
for p in sorted((c.RUN/"download-cache").glob("*")):
 ident=p.stem.rsplit("_",1)[0]
 if ident not in meta:continue
 r=meta[ident];h,t=c.fp(p);assert h["sha256"][:10]==p.stem.rsplit("_",1)[1];hits=[]
 for j,a in enumerate(refs):
  dist=(int(h["dHash"],16)^int(a["dHash"],16)).bit_count();mae=float(c.np.abs(t-ts[j]).mean())if dist<=8 else None
  if h["sha256"]==a["sha256"]or h["pixelHash"]==a["pixelHash"]or(dist<=8 and mae<18):hits.append({"path":a["path"],"sha256":a["sha256"],"dHashDistance":dist,"rgb24Mae":mae})
 out.append({**r,**h,"cachePath":str(p),"fetchStatus":"downloaded-original","dedup":{"referencesCompared":len(refs),"matches":hits},"reencoded":False,"localReconciliation":"Original byte hash independently rechecked; exclusive-create retry errors never overwrite files."})
c.save(c.RUN/sys.argv[1],out);print("reconciled",len(out),"dedup-free",sum(not x["dedup"]["matches"]for x in out),flush=True)
