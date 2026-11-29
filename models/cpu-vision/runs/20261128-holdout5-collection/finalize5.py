"""Human-reviewed selection and image fingerprints only; no recognition imports.
Preflight writes a new plan. Deliver only copies that plan's selected original bytes.
"""
import collect5 as c
import sys,re,json,hashlib,math,shutil
from collections import Counter,defaultdict
from urllib.parse import urlsplit
import numpy as np

def records():
 a={}
 for p in sorted(c.RUN.glob('fetched-*.json')):
  for r in c.read(p):
   if r.get('cachePath'):a[r['id']]=r
 for p in sorted((c.RUN/'download-records').glob('*.json')):
  r=c.read(p)
  if r.get('cachePath'):a[r['id']]=r
 return a

def preflight(name):
 rec=records(); pool=c.read(c.RUN/'pool-audit-05.json'); refs=c.read(c.RUN/'reference-fingerprints.json')
 rt=np.load(c.RUN/'reference-thumbs.npz')['thumbs']; rh=[int(r['dHash'],16) for r in refs]
 arr={}; thumbs={}
 for k,r in rec.items():
  f,t=c.fp(r['cachePath']); assert f['sha256']==r['sha256'],k
  arr[k]={**r,**f};thumbs[k]=t
 print('All original fingerprints rechecked',len(arr),flush=True)
 refhits={};pairs=[]; parent={k:k for k in arr}
 def find(k):
  while parent[k]!=k:parent[k]=parent[parent[k]];k=parent[k]
  return k
 def join(a,b):
  a,b=find(a),find(b)
  if a!=b:parent[max(a,b)]=min(a,b)
 for k,r in arr.items():
  hits=[];dh=int(r['dHash'],16)
  for j,x in enumerate(refs):
   reasons=[];dist=(dh^rh[j]).bit_count();mae=None
   if r['sha256']==x['sha256']:reasons.append('sha256')
   if r['pixelHash']==x['pixelHash']:reasons.append('exifRgbPixelHash')
   if dist<=8:
    mae=float(np.abs(thumbs[k]-rt[j]).mean())
    if mae<18:reasons.append('dHashAndMae')
   if reasons:hits.append({'path':x['path'],'sha256':x['sha256'],'reasons':reasons,'distance':dist,'rgb24Mae':mae})
  if hits:refhits[k]=hits
 keys=sorted(arr)
 for i,k in enumerate(keys):
  r=arr[k];dh=int(r['dHash'],16)
  for h in keys[:i]:
   s=arr[h];reasons=[];dist=(dh^int(s['dHash'],16)).bit_count();mae=None
   if r['sha256']==s['sha256']:reasons.append('sha256')
   if r['pixelHash']==s['pixelHash']:reasons.append('exifRgbPixelHash')
   if dist<=8:
    mae=float(np.abs(thumbs[k]-thumbs[h]).mean())
    if mae<18:reasons.append('dHashAndMae')
   if reasons:join(k,h);pairs.append({'a':h,'b':k,'reasons':reasons,'distance':dist,'rgb24Mae':mae})
 print('Reference/candidate comparisons complete',len(refhits),len(pairs),flush=True)
 # A reference-matched sibling view makes the entire page unavailable.
 leakedpages={c.key(arr[k]['sourceUrl']) for k in refhits}
 photo_refroots={find(k) for k in refhits}
 for k in arr:
  if find(k) in photo_refroots:leakedpages.add(c.key(arr[k]['sourceUrl']))
 used=set(c.read(c.RUN/'used-source-keys.json')); codes=c.read(c.REPO/'models/cpu-vision/official-sku-codes.json')
 labels=set(c.read(c.REPO/'models/cpu-vision/metadata.json')['labels']); aliases=[]
 for p in c.RUN.glob('human-review-amendments-*.json'):aliases+=c.read(p).get('referenceIdentityAliases',[])
 excluded={};good=[];unitparent={}
 def uf(k):
  unitparent.setdefault(k,k)
  while unitparent[k]!=k:unitparent[k]=unitparent[unitparent[k]];k=unitparent[k]
  return k
 def un(a,b):
  a,b=uf(a),uf(b)
  if a!=b:unitparent[max(a,b)]=min(a,b)
 def source(r):
  d=r.get('sourceDomain') or urlsplit(r['sourceUrl']).netloc.lower().removeprefix('www.')
  if any(x in d for x in ['paymore']):return 'PayMore-all-stores'
  if 'hdyytechnology' in r['sourceUrl']:return 'HDYYTechnology-all-language-sites'
  if any(x in d for x in ['tomshardware.com','pcgamer.com','techradar.com']):return 'FuturePublishing'
  return r.get('sourceGroup') or d
 for r0 in pool:
  k=r0['id'];r={**arr[k],**r0};why=[]
  if not r['reviewAudit']['eligibleAfterCurrentAudit']:why+=r['reviewAudit']['exclusions']
  pk=c.key(r['sourceUrl'])
  if pk in used:why.append({'type':'used-source-page'})
  if pk in leakedpages:why.append({'type':'reference-linked-page-or-sibling','referenceHitIds':[h for h in refhits if c.key(arr[h]['sourceUrl'])==pk]})
  rd=r.get('reading',{})
  for f in ['fpo','serial']:
   for a in aliases:
    if r['label']==a['label'] and rd.get(f) and rd.get(f)==a.get(f):why.append({'type':'reference-identity-alias','alias':a})
  for f in ['sSpec','opn']:
   v=rd.get(f)
   if v in codes and codes[v]['sku']!=r['label']:why.append({'type':'human-reading-official-table-conflict','code':v,'tableSku':codes[v]['sku'],'visualLabel':r['label']})
  if r['stratum']=='main' and r['label'] not in labels:why.append({'type':'main-label-not-supported'})
  if r['stratum']=='unsupportedCpu' and r['label'] in labels:why.append({'type':'unsupported-label-is-supported'})
  if r['stratum']=='nonCpu' and ('chassis' in r.get('environmentNote','').lower() or 'hidden' in r.get('environmentNote','').lower()):why.append({'type':'noncpu-ambiguity-hidden-cpu'})
  if why:excluded[k]=why;continue
  r['sourceGroupOriginal']=r.get('sourceGroup');r['sourceGroup']=source(r)
  r['photoGroup']=find(k)
  r['unitOriginal']=r['unitGroup'];node='manual:'+r['unitGroup'];uf(node)
  for f in ['fpo','serial']:
   if rd.get(f):un(node,f"identity:{r['label']}:{f}:{rd[f].upper()}")
  if r['stratum']!='nonCpu':un(node,f"page:{pk}:{r['label'] or 'unknown'}")
  un(node,'photograph:'+find(k));r['_unitNode']=node;good.append(r)
 # Unknown reverse/distant views from a page share the known unit if unambiguous.
 pg=defaultdict(list)
 for r in good:
  if r['stratum']!='nonCpu':pg[c.key(r['sourceUrl'])].append(r)
 for p,rs in pg.items():
  known={r['label'] for r in rs if r['label']}
  if len(known)==1:
   for r in rs[1:]:un(rs[0]['_unitNode'],r['_unitNode'])
 for r in good:
  r['unitGroup']=uf(r.pop('_unitNode'));r['priority']=hashlib.sha256(('2026112805:'+r['id']+':'+r['sha256']).encode()).hexdigest()
 protocol=c.read(c.RUN/'protocol.json');quota={(q['label'],cat):q[cat] for q in protocol['labelQuotas'] for cat in ['散片','盒裝']}
 def draw(capMain,capChallenge):
  selected=[];cc=Counter();src=Counter();units=Counter();photos=set();lc=Counter()
  # Ordered priority is deterministic; no recognition result enters selection.
  for main in [True,False]:
   for r in sorted(good,key=lambda x:x['priority']):
    ismain=r['stratum']=='main'
    if ismain!=main:continue
    key=(r['label'],r['category']) if main else r['stratum'];target=quota.get(key,0) if main else protocol['challengeQuotas'].get(key,0)
    cap=capMain if main else capChallenge;sk=('main' if main else 'challenge',r['sourceGroup'])
    if cc[key]>=target or src[sk]>=cap or units[r['unitGroup']]>=2 or r['photoGroup'] in photos or (main and lc[r['label']]>=6):continue
    selected.append(r);cc[key]+=1;src[sk]+=1;units[r['unitGroup']]+=1;photos.add(r['photoGroup']);lc[r['label']]+=main
  return selected
 capm,capc=30,10
 while True:
  sel=draw(capm,capc);nm=sum(x['stratum']=='main' for x in sel);nc=len(sel)-nm
  a,b=min(capm,nm//10),min(capc,nc//10)
  if (a,b)==(capm,capc):break
  capm,capc=a,b
  if min(capm,capc)<1:raise RuntimeError('Insufficient distinct sources to satisfy actual-count cap')
 ids={x['id'] for x in sel};count=Counter((x['label'],x['category']) for x in sel if x['stratum']=='main')
 qr=[]
 for q in protocol['labelQuotas']:qr.append({'label':q['label'],**{cat:{'target':q[cat],'actual':count[q['label'],cat],'missing':q[cat]-count[q['label'],cat]} for cat in ['散片','盒裝']}})
 groups=defaultdict(list)
 for r in good:groups[r['unitGroup']].append(r['id'])
 for r in good:
  if r['id'] not in ids:excluded[r['id']]=[{'type':'eligible-pool-not-selected','reason':'Fixed quota / seeded priority / same-photo / two-per-unit / actual-count source cap'}]
 # Every downloaded original receives a final disposition, including auxiliary views.
 humanids={r['id'] for r in pool};explicit=[]
 for p in sorted(c.RUN.glob('human-review-*.json')):
  d=c.read(p);explicit+=d.get('rejectedGroups',[])
  for r in d.get('otherExcluded',[]):
   if r['id'] not in ids:excluded[r['id']]=[{'type':'human-excluded','reason':r['reason']}]
 rejected=[]
 for k,r in arr.items():
  if k in ids:continue
  reasons=excluded.get(k,[])
  reasons += [{'type':'human-group-exclusion','reason':x['reason']} for x in explicit if k.startswith(x['idPrefix'])]
  if k in refhits:reasons.append({'type':'reference-fingerprint','matches':refhits[k]})
  if not reasons:reasons=[{'type':'reviewed-not-retained','reason':'Auxiliary/surplus view, incomplete or faint model, screenshots, render, or not a suitable physical test object; see human-review range notes'}]
  rejected.append({'id':k,'path':r['cachePath'],'sha256':r['sha256'],'sourceUrl':r['sourceUrl'],'reasons':reasons})
 stat={'downloadedOriginals':len(arr),'humanEligiblePool':len(pool),'eligibleAfterExtendedAudit':len(good),'selected':len(sel),'main':nm,'mainBare':sum(r['stratum']=='main' and r['category']=='散片' for r in sel),'mainBoxed':sum(r['stratum']=='main' and r['category']=='盒裝' for r in sel),'mainLabels':len({r['label'] for r in sel if r['stratum']=='main'}),'challenge':nc,'challengeByStratum':dict(Counter(r['stratum'] for r in sel if r['stratum']!='main')),'mainSourceGroups':len({r['sourceGroup'] for r in sel if r['stratum']=='main'}),'challengeSourceGroups':len({r['sourceGroup'] for r in sel if r['stratum']!='main'}),'mainLargestSourceCount':max(Counter(r['sourceGroup'] for r in sel if r['stratum']=='main').values(),default=0),'challengeLargestSourceCount':max(Counter(r['sourceGroup'] for r in sel if r['stratum']!='main').values(),default=0),'actualMainSourceCap':capm,'actualChallengeSourceCap':capc,'mainMissing':300-nm,'challengeMissing':100-nc}
 c.save(c.RUN/(name+'-audit.json'),{'referencePaths':len(refs),'referenceUniqueSha':len({r['sha256'] for r in refs}),'allDownloadsReferenceHits':refhits,'allDownloadsPhotoPairs':pairs,'sameUnitMergedGroups':{k:v for k,v in groups.items() if len(v)>1},'referenceIdentityAliases':aliases,'staticHumanCodeCrosscheck':True,'recognitionExecuted':False,'limitations':['Old reference serials/source URLs are incompletely documented; no detected match is not proof of physical independence.','Public owner hash plus human background notes group marketplace photos; platform-wide domain counts also reported.','FPO is conservatively grouped within model, not asserted globally unique.']})
 c.save(c.RUN/(name+'.json'),{'stats':stat,'selected':sel,'quotas':qr,'rejected':rejected,'frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'recognitionExecuted':False})
 print(json.dumps(stat,ensure_ascii=False),flush=True)

if __name__=='__main__':preflight(sys.argv[1])
