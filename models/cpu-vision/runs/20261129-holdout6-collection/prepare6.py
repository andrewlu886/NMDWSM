import collect6 as c
from pathlib import Path
from collections import defaultdict,Counter
from concurrent.futures import ThreadPoolExecutor
import json,re,random,hashlib

_exclusive_save=c.save
def save_same_or_new(p,x):
 if Path(p).exists():assert c.read(p)==x,'Existing output differs; choose a new version: '+str(p)
 else:_exclusive_save(p,x)
c.save=save_same_or_new

H5=c.RUN.parent/'20261128-holdout5-collection'
labels=c.read(c.REPO/'models/cpu-vision/metadata.json')['labels'];missing=c.read(H5/'missing-by-label-v2.json');rng=random.Random(2026112906)
ml={q['label']:q for q in missing};order=list(labels);rng.shuffle(order)
jobs=[];balance=Counter()
for l in sorted(order,key=lambda x:(x not in ml,order.index(x))):
 choices=['散片','盒裝'];rng.shuffle(choices)
 cat=min(choices,key=lambda cat:(-ml.get(l,{}).get(cat,{}).get('missing',0),balance[cat]))
 jobs.append((l,cat));balance[cat]+=1
second=sorted(order,key=lambda x:(-sum(ml.get(x,{}).get(cat,{}).get('missing',0) for cat in ['散片','盒裝']),order.index(x)))
for l in second:
 if len(jobs)>=170:break
 cat='盒裝' if (l,'散片') in jobs else '散片'
 if balance[cat]>=85:continue
 jobs.append((l,cat));balance[cat]+=1
assert len(jobs)==170 and balance=={'散片':85,'盒裝':85}
quota=[{'label':l,**{cat:int((l,cat) in jobs) for cat in ['散片','盒裝']}} for l in labels]
c.save(c.RUN/'protocol.json',{'version':1,'inheritedProtocol':str(H5/'protocol.json'),'inheritedSelectionFormat':str(H5/'selection-v2.json'),'seed':2026112906,'mainTarget':170,'mainBareTarget':85,'mainBoxedTarget':85,'challengeTarget':90,'challengeQuotas':{'nonCpu':30,'notLegibleSupportedCpu':30,'unsupportedCpu':30},'labelQuotas':quota,'unitMaximum':2,'sourceGroupMaximum':2,'sourceCapAcrossAllStrata':True,'preferNewPhotographicOwners':True,'priorityMissingByLabel':str(H5/'missing-by-label-v2.json'),'sampling':'Natural public used CPU photographs; exact model searches, no easy/hard/OCR-success targeting. Fixed label/category quotas and seeded priority; no model outputs. Borderline separated, never core.','quality':'Physical photographs, no digital watermark/overlay/mosaic/altered SKU/render/screens. Main complete human-readable printed model including suffix.','referenceScopes':['train','val','test','fixedTest','holdout3','holdout4-including-rejected','holdout5-including-rejected-and-challenge','blind','distractor','retake','all-web-collections','all-user-reviews'],'frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False,'trainingExecuted':False})

paths={};occ={};sources=set();owners=set();identity=[]
def imagepath(s):return isinstance(s,str) and not s.startswith(('http:','https:','data:','//','\\\\')) and len(s)<700 and Path(s).suffix.lower() in c.EXT
def add(s,expected,where):
 if not imagepath(s):return
 expected=expected if isinstance(expected,str) and re.fullmatch('[0-9a-fA-F]{64}',expected) else None
 key=(s,expected);occ.setdefault(key,{'recordedPath':s,'expectedSha256':expected,'records':[]})
 if len(occ[key]['records'])<4:occ[key]['records'].append(where)
def walk(v,where):
 if isinstance(v,dict):
  source=v.get('sourceUrl') or v.get('sourceURL') or v.get('pageUrl')
  if isinstance(source,str) and source.startswith('http'):sources.add(c.key(source))
  for k in ['sourceGroup','sourceGroupV1','sourceGroupOriginal']:
   if isinstance(v.get(k),str):owners.add(v[k])
  rd=v.get('reading') or v.get('claudeReading')
  if isinstance(rd,dict) or v.get('entityGroup') or v.get('unitGroup'):identity.append({'record':where,'label':v.get('label') or v.get('model'),'reading':rd,'unitGroup':v.get('unitGroup') or v.get('entityGroup'),'sha256':v.get('sha256'),'sourceUrl':source})
  for k,x in v.items():
   if imagepath(k):add(k,x,where)
   if imagepath(x):
    expected=v.get('sha256') or v.get('sha')
    if k.lower() in ['parentpath','originalpath','parentfile']:expected=v.get('parentSha256') or v.get('originalSha256') or expected
    if k.lower() in ['sourcepath','sourcefile']:expected=v.get('sourceSha256') or expected
    add(x,expected,where)
   elif isinstance(x,(dict,list)):walk(x,where)
 elif isinstance(v,list):
  for x in v:
   if imagepath(x):add(x,None,where)
   elif isinstance(x,(dict,list)):walk(x,where)
roots=[Path('C:/Users/leo20/Desktop/cpu訓練'),c.BASE/'cpu',c.BASE/'cpu-holdout4',c.BASE/'cpu-holdout5',c.REPO/'reports',c.REPO/'models/cpu-vision/runs']
roots +=[p for p in (c.REPO/'.cache').iterdir() if p.is_dir() and 'venv' not in p.name and (p.name.startswith(('cpu-','codex-cpu')) or p.name in ['user-cpu-image-test','image-consistency'])]
for root in roots:
 if not root.exists():continue
 for p in root.rglob('*'):
  if not p.is_file() or p.is_relative_to(c.RUN):continue
  if p.suffix.lower() in c.EXT:paths[str(p.resolve())]={'path':str(p.resolve()),'scopes':[str(root)]}
  if p.suffix.lower()=='.json':
   try:walk(c.read(p),str(p))
   except (ValueError,UnicodeError):pass
for p in [H5/'used-source-keys.json',c.H4/'used-source-keys.json']:
 if p.exists():sources.update(c.read(p))
print('physical image paths',len(paths),'recorded path/hash combinations',len(occ),flush=True)
c.save(c.RUN/'used-source-keys.json',sorted(x for x in sources if x))
c.save(c.RUN/'used-source-groups.json',sorted(owners))
c.save(c.RUN/'documentary-identities.json',identity)
def resolve_direct(s):
 p=Path(s)
 candidates=[p]
 marker='新增資料夾 (2)'
 if marker in s and not any(x in s for x in ['cpu-holdout','新增資料夾 (2)\\cpu\\','新增資料夾 (2)/cpu/']):candidates.append(Path(s.replace(marker,marker+'\\cpu',1)))
 if not p.is_absolute():candidates.extend([c.REPO/p,Path('C:/Users/leo20/Desktop/cpu訓練')/p,c.BASE/'cpu'/p])
 for x in candidates:
  try:
   if x.is_file():return x.resolve()
  except OSError:pass
 return None
for (s,h),v in occ.items():
 p=resolve_direct(s)
 if p:paths.setdefault(str(p),{'path':str(p),'scopes':['manifest-reference']})
raw=[];thumb=[];bad=[]
def one(v):
 try:f,t=c.fp(v['path']);return {**v,**f},t,None
 except Exception as e:return None,None,{'path':v['path'],'error':str(e)}
with ThreadPoolExecutor(max_workers=4) as ex:
 for v,t,e in ex.map(one,paths.values()):
  if e:bad.append(e)
  else:raw.append(v);thumb.append(t)
byhash=defaultdict(list)
for r in raw:byhash[r['sha256']].append(r['path'])
aliases=[];unresolved=[]
for (s,h),v in occ.items():
 p=resolve_direct(s)
 if p:
  if str(p)!=s:aliases.append({**v,'resolvedPath':str(p),'method':'existing-path-or-known-folder-relocation'})
 elif h and h.lower() in byhash:aliases.append({**v,'resolvedPath':byhash[h.lower()][0],'method':'exact-sha256-existing-copy'})
 else:unresolved.append(v)
c.save(c.RUN/'reference-fingerprints.json',raw)
with (c.RUN/'reference-thumbs.npz').open('xb') as f:c.np.savez_compressed(f,thumbs=c.np.stack(thumb))
c.save(c.RUN/'reference-path-audit.json',{'physicalReferences':len(raw),'uniqueSha256':len(byhash),'unreadableCount':len(bad),'unreadable':bad,'recordedPathHashCombinations':len(occ),'resolvedAliases':aliases,'unresolvedRecordedPaths':unresolved,'unresolvedRecordedPathCount':len(unresolved),'note':'Physical reference read errors and historical missing aliases are reported separately; do not hide unresolved dataset paths.'})
c.save(c.RUN/'used-source-keys.json',sorted(x for x in sources if x))
c.save(c.RUN/'used-source-groups.json',sorted(owners))
c.save(c.RUN/'documentary-identities.json',identity)
# Protect all old models/runs/images/site plus all prior collection artefacts.
protected={Path(r['path']) for r in raw}
for root in [c.REPO/'models/cpu-vision',c.REPO/'reports',c.REPO/'scripts',c.REPO/'src',c.REPO/'public']:
 for p in root.rglob('*'):
  if p.is_file() and not p.is_relative_to(c.RUN):protected.add(p)
with ThreadPoolExecutor(max_workers=4) as ex:before=dict(zip(map(str,sorted(protected)),ex.map(c.sha,sorted(protected))))
c.save(c.RUN/'protected-before.json',before)
c.save(c.RUN/'baseline.json',{'referencePaths':len(raw),'referenceUniqueSha':len(byhash),'referenceUnreadableCount':len(bad),'unresolvedHistoricalPaths':len(unresolved),'protectedFiles':len(before),'usedSourcePages':len(sources),'usedSourceGroups':len(owners),'seed':2026112906,'recognitionExecuted':False,'trainingExecuted':False})
print(json.dumps(c.read(c.RUN/'baseline.json')),flush=True)
