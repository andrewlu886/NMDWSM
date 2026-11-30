"""Read-only inventory and fingerprinting. No recognition imports or calls."""
import sys, json, re, hashlib, time
from pathlib import Path
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode=True
import collect7 as c
OLD=c.RUN.parent/'20261129-holdout6-collection'
prior=c.read(OLD/'reference-fingerprints-v2.json')
pt=c.np.load(OLD/'reference-thumbs-v2.npz')['thumbs']
cached={r['sha256']:(r,pt[i]) for i,r in enumerate(prior)}
paths={str(Path(r['path']).resolve()):{'path':str(Path(r['path']).resolve()),'scopes':r.get('scopes',[])} for r in prior if Path(r['path']).is_file()}
occ={};sources=set(c.read(OLD/'used-source-keys.json'));groups=set(c.read(OLD/'used-source-groups.json'));ident=[]
def imagepath(s):
 return isinstance(s,str) and len(s)<700 and not s.startswith(('http:','https:','data:','//','\\\\')) and Path(s).suffix.lower() in c.EXT
def walk(v,where):
 if isinstance(v,dict):
  for k in ['sourceUrl','sourceURL','finalSourceUrl','pageUrl','originalSourceUrl']:
   u=v.get(k)
   if isinstance(u,str) and u.startswith('http'):sources.add(c.key(u))
  for k in ['sourceGroup','sourceGroupV1','sourceGroupOriginal']:
   if isinstance(v.get(k),str):groups.add(v[k])
  rd=v.get('reading') or v.get('claudeReading')
  if isinstance(rd,dict) or v.get('entityGroup') or v.get('unitGroup'):
   ident.append({'record':where,'label':v.get('label') or v.get('model'),'reading':rd,'unitGroup':v.get('unitGroup')or v.get('entityGroup'),'sha256':v.get('sha256'),'sourceUrl':v.get('sourceUrl')})
  for k,x in v.items():
   if imagepath(k):occ.setdefault((k,x if isinstance(x,str)and re.fullmatch('[0-9a-fA-F]{64}',x)else None),where)
   if imagepath(x):
    h=v.get('sha256')or v.get('sha')
    if k.lower() in ['parentpath','originalpath','parentfile']:h=v.get('parentSha256')or v.get('originalSha256')or h
    if k.lower() in ['sourcepath','sourcefile']:h=v.get('sourceSha256')or h
    h=h.lower()if isinstance(h,str)and re.fullmatch('[0-9a-fA-F]{64}',h)else None
    occ.setdefault((x,h),where)
   elif isinstance(x,(dict,list)):walk(x,where)
 elif isinstance(v,list):
  for x in v:
   if imagepath(x):occ.setdefault((x,None),where)
   elif isinstance(x,(dict,list)):walk(x,where)
roots=[Path('C:/Users/leo20/Desktop/cpu訓練'),c.BASE/'cpu',c.BASE/'cpu-holdout4',c.BASE/'cpu-holdout5',c.BASE/'cpu-holdout6',c.REPO/'reports',c.REPO/'models/cpu-vision/runs']
roots += [p for p in (c.REPO/'.cache').iterdir()if p.is_dir()and 'venv'not in p.name and(p.name.startswith(('cpu-','codex-cpu'))or p.name in ['user-cpu-image-test','image-consistency'])]
protected=set()
for root in roots:
 if not root.exists():continue
 for p in root.rglob('*'):
  if not p.is_file()or p.is_relative_to(c.RUN):continue
  protected.add(p.resolve())
  if p.suffix.lower()in c.EXT:paths.setdefault(str(p.resolve()),{'path':str(p.resolve()),'scopes':[str(root)]})
  elif p.suffix.lower()=='.json':
   try:walk(c.read(p),str(p))
   except (ValueError,UnicodeError):pass
print('inventory',len(paths),'recorded',len(occ),flush=True)
def direct(s):
 p=Path(s);choices=[p]
 if '新增資料夾 (2)'in s and not any(x in s for x in ['cpu-holdout','新增資料夾 (2)\\cpu\\','新增資料夾 (2)/cpu/']):choices.append(Path(s.replace('新增資料夾 (2)','新增資料夾 (2)\\cpu',1)))
 if not p.is_absolute():choices.extend([c.REPO/p,Path('C:/Users/leo20/Desktop/cpu訓練')/p,c.BASE/'cpu'/p])
 for q in choices:
  try:
   if q.is_file():return q.resolve()
  except OSError:pass
for s,h in occ:
 p=direct(s)
 if p:paths.setdefault(str(p),{'path':str(p),'scopes':['manifest-reference']})
recovery=c.read(OLD/'reference-path-audit-v2.json')['verifiedRecovery']
fingerprints=[];thumbs=[];errors=[];filehash={}
def one(v):
 p=Path(v['path'])
 try:
  h=c.sha(p)
  if h in cached:
   old,t=cached[h];return {**v,**{k:old[k]for k in ['sha256','pixelHash','dHash','size']}},t,h,None
  if str(p)==recovery['oldPath']:
   q=Path(recovery['newPath']);assert c.sha(q)==recovery['newSha256'];assert q.read_bytes().startswith(p.read_bytes());f,t=c.fp(q)
   return {**v,**f,'originalTruncatedSha256':h,'fingerprintRecoveryPath':str(q),'recoveryMethod':'same-url full original verified by exact-byte prefix; old bytes untouched'},t,h,None
  f,t=c.fp(p);return {**v,**f},t,h,None
 except Exception as e:return v,None,None,{'path':str(p),'error':str(e)}
with ThreadPoolExecutor(max_workers=4)as ex:
 for i,(r,t,h,e)in enumerate(ex.map(one,paths.values()),1):
  if e:errors.append(e)
  else:fingerprints.append(r);thumbs.append(t);filehash[r['path']]=h
  if i%2000==0:print('fingerprinted',i,flush=True)
byhash=defaultdict(list);byname=defaultdict(list)
for r in fingerprints:
 byhash[r['sha256']].append(r['path']);byname[Path(r['path']).name].append(r['path'])
 if r.get('originalTruncatedSha256'):byhash[r['originalTruncatedSha256']].append(r['path'])
aliases=[];unresolved=[]
for(s,h),where in occ.items():
 p=direct(s)
 if p:
  if str(p)!=s:aliases.append({'recordedPath':s,'resolvedPath':str(p),'method':'existing-known-relocation','record':where})
 elif h and h in byhash:aliases.append({'recordedPath':s,'expectedSha256':h,'resolvedPath':byhash[h][0],'method':'exact-sha256-existing-copy','record':where})
 elif len(byname.get(Path(s).name,[]))==1:aliases.append({'recordedPath':s,'resolvedPath':byname[Path(s).name][0],'method':'unique-identical-basename-no-recorded-sha','record':where})
 else:unresolved.append({'recordedPath':s,'expectedSha256':h,'record':where})
c.save(c.RUN/'reference-fingerprints-v2.json',fingerprints)
with(c.RUN/'reference-thumbs-v2.npz').open('xb')as f:c.np.savez_compressed(f,thumbs=c.np.stack(thumbs))
c.save(c.RUN/'reference-path-audit.json',{'referencePaths':len(fingerprints),'uniqueSha256':len(byhash),'errors':errors,'unreadableCount':len(errors),'recordedReferences':len(occ),'aliases':aliases,'unresolved':unresolved,'unresolvedCount':len(unresolved),'knownTruncatedRecovery':recovery})
c.save(c.RUN/'used-source-keys.json',sorted(x for x in sources if x));c.save(c.RUN/'used-source-groups.json',sorted(groups));c.save(c.RUN/'documentary-identities.json',ident)
for root in[c.REPO/'models/cpu-vision',c.REPO/'scripts',c.REPO/'src',c.REPO/'public',c.REPO/'data/cpu-library']:
 protected.update(p.resolve()for p in root.rglob('*')if p.is_file()and not p.is_relative_to(c.RUN))
with ThreadPoolExecutor(max_workers=4)as ex:before=dict(zip(map(str,sorted(protected)),ex.map(c.sha,sorted(protected))))
c.save(c.RUN/'protected-before.json',before)
c.save(c.RUN/'baseline.json',{'referencePaths':len(fingerprints),'unreadable':len(errors),'unresolved':len(unresolved),'protectedFiles':len(before),'sourcePages':len(sources),'sourceGroups':len(groups),'newInferenceExecuted':False})
print(json.dumps(c.read(c.RUN/'baseline.json')),flush=True)
