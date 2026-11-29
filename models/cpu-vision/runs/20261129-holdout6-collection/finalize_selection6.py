"""Human-only selection audit, then exclusive original-byte staging. No inference imports."""
import collect6 as c
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,random,sys,re

MODE=sys.argv[1]
VERSION=5
H5=c.RUN.parent/'20261128-holdout5-collection'
ALIASES=c.read(c.RUN/'source-group-aliases-v2.json')['canonical']
SUPPORTED={r['label'] for r in c.read(c.RUN/'protocol.json')['labelQuotas']}
def sg(r):
 g=r.get('sourceGroup') or r.get('sourceDomain')
 return ALIASES.get(g,ALIASES.get(r.get('sourceDomain'),g))
def listing(u):
 k=c.key(u)
 if 'kleinanzeigen.de/' in k:
  m=re.search(r'/(\d{8,})-\d+-\d+/?$',k)
  if m:return '//kleinanzeigen.de/listing/'+m[1]
 if 'willhaben.at/' in k:
  m=re.search(r'-(\d{7,})/?$',k)
  if m:return '//willhaben.at/listing/'+m[1]
 return k
def ids(r):
 rd=r.get('reading') or {};out=set();label=r.get('visualLabel') or r.get('label')
 if not isinstance(rd,dict):return out
 for k,v in rd.items():
  kind='fpo' if 'fpo' in k.lower() else ('serial' if 'serial' in k.lower() else None)
  if kind and isinstance(v,str):
   token=re.sub('[^A-Z0-9]','',v.upper())
   if len(token)>=7:out.add((label,kind,token))
 for k,v in (r.get('contextIdentity') or {}).items():
  if k in ['fpo','serial','serialTentative'] and isinstance(v,str):
   out.add((r.get('contextLabel') or label,'fpo' if k=='fpo' else 'serial',re.sub('[^A-Z0-9]','',v.upper())))
 # A rear view can carry a reviewed same-unit identity without visible text.
 m=re.fullmatch(r'identity:(.+):(fpo|serial):([A-Za-z0-9]+)',str(r.get('unitGroup','')))
 if m:out.add((m[1],m[2],m[3].upper()))
 return out
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

if MODE=='audit':
 # Latest human correction wins, including rejections; never take query labels as truth.
 rr={};reviewfiles={}
 for p in sorted(c.RUN.glob('human-review-*.json')):
  for r in c.read(p):rr[r['id']]=dict(r);reviewfiles[r['id']]=str(p)
 eligible=[r for r in rr.values() if r.get('status','').startswith('eligible')]
 h5=c.read(H5/'selection-v2.json')['items'];h5groups={sg(x) for x in h5};h5listings={listing(x['sourceUrl']) for x in h5};h5units={x.get(k) for x in h5 for k in ['unitGroup','unitOriginal'] if x.get(k)};h5ids=set().union(*(ids(x) for x in h5))
 oldpages={listing(x) for x in c.read(c.RUN/'used-source-keys.json')};oldidentity=c.read(c.RUN/'documentary-identities.json')
 oldgroups={ALIASES.get(x,x) for x in c.read(c.RUN/'used-source-groups.json')}
 blocked_listings={listing(x['sourceUrl']) for p in (c.RUN/'download-records').glob('*.json') if (x:=c.read(p)).get('sourceUrl') and x.get('dedup',{}).get('matches')}
 refs=c.read(c.RUN/'reference-fingerprints-v2.json');rt=c.np.load(c.RUN/'reference-thumbs-v2.npz')['thumbs']
 # Unit grouping is conservative: same listing, recorded identity, or reviewed H5 group.
 parent={r['id']:r['id'] for r in eligible}
 def root(i):
  if parent[i]!=i:parent[i]=root(parent[i])
  return parent[i]
 def union(a,b):
  a,b=root(a),root(b)
  if a!=b:parent[max(a,b)]=min(a,b)
 seen={}
 for r in eligible:
  keys=[('listing',listing(r['sourceUrl']))]
  if r.get('unitGroup'):keys.append(('reviewed-unit',r['unitGroup']))
  keys.extend(('identity',i) for i in ids(r))
  for k in keys:
   if k in seen:union(r['id'],seen[k])
   else:seen[k]=r['id']
 members=defaultdict(list)
 for r in eligible:members[root(r['id'])].append(r['id'])
 canonicalunit={i:'h6:unit:'+hashlib.sha256('|'.join(sorted(members[root(i)])).encode()).hexdigest()[:16] for i in parent}
 audit=[];valid=[];thumbs={};reasons={}
 for n,r in enumerate(eligible,1):
  r=dict(r);reuse=r.get('origin')=='holdout5-unselected-pool';why=[]
  # Unreadable views intentionally have no photo-level SKU truth. Preserve that
  # distinction while checking the manually reviewed gallery's supported context.
  contextual_reuse={'h5b03-015-i02':'R7-7700X','h5b03-042-i01':'i7-12700K','h5b03-049-i02':'R5-7600X','h5b03-007-i02':'R5-5600X','h5b03-091-i03':'R5-8600G','h5b03-092-i03':'R5-8600G','h5b03-031-i02':'i3-13100F','h5b03-047-i02':'R5-7600X','h5b03-040-i02':'i7-12700K','h5b03-076-i02':'i7-13700KF','h5b03-136-i02':'i5-13600K','h5b03-008-i03':'R5-5600X'}
  if r['stratum']=='notLegibleSupportedCpu':
   r['contextLabel']=r.get('label') or contextual_reuse.get(r.get('originalId'))
   r['photoLevelSkuTruth']=None
  if r['stratum']=='nonCpu':r['category']='nonCpu'
  qlabel=r.get('collectionQueryLabel',r.get('label'));r['collectionQueryLabel']=qlabel
  if r['stratum'] in ['main','unsupportedCpu']:
   assert r.get('humanReviewed') and r.get('nativeInspected'),r['id']
   assert r.get('visualLabel')==r.get('label'),r['id']
  if r['stratum']=='main' and r['label'] not in SUPPORTED:why.append('Main truth outside fixed supported labels')
  if r['stratum']=='unsupportedCpu' and r['label'] in SUPPORTED:why.append('Unsupported truth actually supported')
  if r['stratum']=='notLegibleSupportedCpu' and r.get('contextLabel') not in SUPPORTED:why.append('No supported contextual SKU established')
  if reuse:
   if sg(r) in h5groups:why.append('Same canonical sourceGroup as H5 selection-v2')
   if listing(r['sourceUrl']) in h5listings:why.append('Same listing as H5 selection-v2')
   if r.get('unitGroup') in h5units or ids(r)&h5ids:why.append('Same reviewed unit/visible identity as H5 selection-v2')
  else:
   if listing(r['sourceUrl']) in oldpages:why.append('Historical source/listing already used')
   if sg(r) in oldgroups:why.append('Historical canonical sourceGroup; no independently established new owner')
   if listing(r['sourceUrl']) in blocked_listings:why.append('Another photo from same listing matches historical reference; conservative listing exclusion')
  identhits=[]
  for label,kind,t in ids(r):
   for old in oldidentity:
    # Selected H5 checked separately with current canonical source/identity grouping.
    # The user explicitly permits unused H5-pool provenance; no other set is exempt.
    if reuse and str(H5).lower() in old['record'].lower():continue
    if t in c.json.dumps([old.get('reading'),old.get('unitGroup')],ensure_ascii=False).upper():
     identhits.append({'token':t,'record':old['record'],'unitGroup':old.get('unitGroup')})
  if identhits:why.append('Historical documented CPU identity match or possible match')
  h,t=c.fp(r['cachePath']);assert h['sha256']==r['sha256'],r['id'];thumbs[r['id']]=t
  hits=[];selfhits=[]
  for j,o in enumerate(refs):
   d=(int(h['dHash'],16)^int(o['dHash'],16)).bit_count();mae=float(c.np.abs(t-rt[j]).mean()) if d<=8 else None
   if h['sha256']==o['sha256'] or h['pixelHash']==o['pixelHash'] or (d<=8 and mae<18):
    hit={'path':o['path'],'sha256':o['sha256'],'dHashDistance':d,'rgb24Mae':mae}
    own=reuse and h['sha256']==o['sha256'] and Path(o['path']).is_relative_to(H5)
    (selfhits if own else hits).append(hit)
  if hits:why.append('Historical image fingerprint match')
  q={**r,**h,'sourceGroupOriginal':r['sourceGroup'],'sourceGroup':sg(r),'unitOriginal':r.get('unitGroup'),'unitGroup':canonicalunit[r['id']],'sourceKey':listing(r['sourceUrl']),'queryHintDiffersFromVisualLabel':bool(r.get('visualLabel') and qlabel!=r['visualLabel']),'humanReviewRecord':reviewfiles[r['id']],'independentUnitVerified':False,'sourceOriginalPhotographerVerified':False,'sourceIndependenceStatus':'No recorded old CPU identity found; unrecorded/unreadable serials cannot prove independence','sourceRelation':'newSource','sourcePreviouslySeenInUnselectedPool':reuse,'origin':r.get('origin','fresh-public-web'),'sourceNoveltyScope':'Authorized never-evaluated H5 pool, not H5-selected/evaluated sources' if reuse else 'New public listing/page against documentary URL inventory','claudeReviewStatus':'pending','frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False,'trainingExecuted':False,'dedup':{'referencePathsCompared':len(refs),'matches':hits,'authorizedH5UnselectedSelfMatches':selfhits,'identityMatches':identhits}}
  audit.append({'id':r['id'],'sha256':h['sha256'],'referenceMatches':hits,'authorizedH5UnselectedSelfMatches':selfhits,'identityMatches':identhits,'reasons':why})
  if why:reasons[r['id']]=why
  else:valid.append(q)
  if n%80==0:print('final candidate audit',n,'/',len(eligible),flush=True)
 blocked_units={canonicalunit[x['id']] for x in audit if x['referenceMatches'] or x['identityMatches']}
 for r in valid:
  if r['unitGroup'] in blocked_units:reasons[r['id']]=['Related same-unit candidate matches historical photo or identity']
 valid=[r for r in valid if r['id'] not in reasons]
 # Isolate from development runs using only path+SHA; never inspect outcome fields.
 dev=c.read(c.RUN.parent/'20261129-rule-b4b/b4-raw.json');devsha={x.get('sha256') for x in dev if isinstance(x,dict)};overlap=[r['id'] for r in valid if r['sha256'] in devsha]
 assert not overlap,('Already evaluated candidate SHA',overlap)
 isolation={'recordPath':str(c.RUN.parent/'20261129-rule-b4b/b4-raw.json'),'recordSha256':sha(c.RUN.parent/'20261129-rule-b4b/b4-raw.json'),'records':len(dev),'metadataFieldsRead':['path','sha256'],'selectedCandidateShaOverlap':overlap,'claudeAttestationBridgeMessage':288,'recognitionExecutedByCollection':False}
 # Fixed seed, reuse first, core before borderline; outcomes are never consulted.
 rng=random.Random(2026112906);rng.shuffle(valid)
 prior={x['id'] for x in c.read(c.RUN/'selection.json')['items']} if VERSION>=5 else set()
 valid.sort(key=lambda r:(bool(r.get('reviewBorderline')),r['id'] not in prior,r.get('origin')!='holdout5-unselected-pool'))
 source=Counter();unit=Counter();model=Counter();bucket=Counter();chosen=[];pairs=[]
 for r in valid:
  why=[];border=bool(r.get('reviewBorderline'));s=r['stratum'];b='main-borderline' if s=='main' and border else ('main-core' if s=='main' else ('challenge-borderline' if border else 'challenge-'+s))
  if source[r['sourceGroup']]>=2:why.append('Source group maximum2 across all buckets')
  if unit[r['unitGroup']]>=2:why.append('Same CPU/object unit maximum2')
  if s=='main' and model[r['label']]>=2:why.append('Main model maximum2 across core/borderline')
  limit=100 if b=='main-core' else (30 if b.startswith('challenge-') and not border else None)
  if limit is not None and bucket[b]>=limit:why.append('Fixed bucket quota reached')
  if not why:
   for old in chosen:
    d=(int(r['dHash'],16)^int(old['dHash'],16)).bit_count();mae=float(c.np.abs(thumbs[r['id']]-thumbs[old['id']]).mean()) if d<=8 else None
    if r['sha256']==old['sha256'] or r['pixelHash']==old['pixelHash'] or (d<=8 and mae<18):
     why.append('Same/near photograph already selected:'+old['id']);pairs.append({'a':r['id'],'b':old['id'],'dHashDistance':d,'rgb24Mae':mae});break
  if why:reasons[r['id']]=why;continue
  r['evaluationBucket']=b;r['dedup']['mutualSelectedMatches']=[];chosen.append(r);source[r['sourceGroup']]+=1;unit[r['unitGroup']]+=1;bucket[b]+=1
  if s=='main':model[r['label']]+=1
 # Same source listing without identities stays conservatively one unit.
 mainunits={r['unitGroup'] for r in chosen if r['stratum']=='main'}
 for r in chosen:
  r['sharedUnitWithMain']=r['stratum']!='main' and r['unitGroup'] in mainunits
  r['photoGroup']='h6:photo:'+r['pixelHash'][:16]
 main=[r for r in chosen if r['stratum']=='main'];challenge=[r for r in chosen if r['stratum']!='main'];core=[r for r in main if not r.get('reviewBorderline')]
 def stats_part(a):return {'images':len(a),'core':sum(not x.get('reviewBorderline') for x in a),'borderline':sum(bool(x.get('reviewBorderline')) for x in a),'unitGroups':len({x['unitGroup'] for x in a}),'sourceGroups':len({x['sourceGroup'] for x in a}),'byCategory':dict(Counter(x['category'] for x in a)),'byStratum':dict(Counter(x['stratum'] for x in a)),'kleinanzeigen':sum('kleinanzeigen' in x.get('sourceDomain','') for x in a),'otherDomains':sum('kleinanzeigen' not in x.get('sourceDomain','') for x in a)}
 stats={'selected':len(chosen),'main':stats_part(main),'mainCore':stats_part(core),'challenge':stats_part(challenge),'buckets':dict(bucket),'allUnitGroups':len({x['unitGroup'] for x in chosen}),'sharedChallengeImagesWithMain':sum(x['sharedUnitWithMain'] for x in chosen),'mainLabels':len({x['label'] for x in core}),'selectedReuseImages':sum(x['origin']=='holdout5-unselected-pool' for x in chosen),'maximumSourceGroupImages':max(source.values(),default=0),'remainingMainCore':max(0,100-len(core)),'remainingChallengeCore':{s:max(0,30-bucket['challenge-'+s]) for s in ['nonCpu','notLegibleSupportedCpu','unsupportedCpu']}}
 limitations=['Where old or new serial/FPO/source records are unavailable, entity independence is unproven; no matching recorded entity found is not proof of a different CPU.','Authorized H5 unselected originals are reused with self-SHA provenance disclosed, never described as never-before-downloaded photos.','54/46-style category balance is descriptive; no image is added/removed on the basis of model predictions.','Four protected metadata/code files changed outside collection; full differences and Claude #288 attribution retained. Old image/run hashes have no reported differences.']
 proposal={'version':1,'status':'pending-Claude-review','protocolPath':str(c.RUN/'protocol-v5.json'),'seed':2026112906,'stats':stats,'items':chosen,'frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False,'trainingExecuted':False,'scoringPolicy':c.read(c.RUN/'protocol-v5.json')['scoringPolicy'],'limitations':limitations}
 proposal['version']=VERSION
 c.save(c.RUN/f'selection-proposed-v{VERSION}.json',proposal)
 c.save(c.RUN/f'candidate-audit-final-v{VERSION}.json',{'candidateCount':len(eligible),'referencePaths':len(refs),'referenceUniqueSha':len({x['sha256'] for x in refs}),'unreadableReferencePaths':0,'unresolvedHistoricalDatasetPaths':0,'threshold':{'dHashMax':8,'rgb24MaeExclusiveMax':18,'maeSize':[24,24]},'rows':audit,'mutualCandidatePhotoMatches':pairs,'excludedOrReserve':reasons,'unitMembers':dict(members)})
 c.save(c.RUN/f'development-isolation-audit-v{VERSION}.json',isolation)
 print(c.json.dumps(stats,ensure_ascii=False,indent=2),flush=True)

elif MODE=='stage':
 proposal=c.read(c.RUN/f'selection-proposed-v{VERSION}.json');s=proposal['stats'];assert s['remainingMainCore']==0 and not any(s['remainingChallengeCore'].values()),s
 dest=c.BASE/'cpu-holdout6';assert not dest.exists(),'Destination already exists; stop rather than overwrite'
 plan=[]
 for r in proposal['items']:
  context=r.get('contextLabel') or r.get('label')
  parent=dest/'_challenge'/'nonCpu' if r['stratum']=='nonCpu' else dest/context/r['category']
  p=parent/(r['id']+'_'+r['sha256'][:10]+Path(r['cachePath']).suffix)
  assert not p.exists(),str(p);assert sha(r['cachePath'])==r['sha256'];plan.append((r,p))
 assert len({str(p).lower() for r,p in plan})==len(plan)
 c.save(c.RUN/'copy-plan.json',{'selectionProposalPath':str(c.RUN/f'selection-proposed-v{VERSION}.json'),'selectionProposalSha256':sha(c.RUN/f'selection-proposed-v{VERSION}.json'),'files':[{'id':r['id'],'source':r['cachePath'],'destination':str(p),'sha256':r['sha256']} for r,p in plan]})
 receipts=c.RUN/'copy-receipts';receipts.mkdir(exist_ok=False)
 ledger=[]
 for r,p in plan:
  p.parent.mkdir(parents=True,exist_ok=True)
  with Path(r['cachePath']).open('rb') as src,p.open('xb') as out:
   while b:=src.read(1024*1024):out.write(b)
  assert sha(p)==r['sha256'];r['path']=str(p);r['reencoded']=False
  ledger.append({'id':r['id'],'source':r['cachePath'],'destination':str(p),'sha256':r['sha256'],'exclusiveCreate':True,'copiedOriginalBytes':True})
  c.save(receipts/(r['id']+'.json'),ledger[-1])
 c.save(c.RUN/'copy-ledger.json',ledger)
 c.save(c.RUN/'selection-staged.json',proposal)
 print('Copied and SHA-verified',len(ledger),'original files; pending final report.',flush=True)
 c.save(c.RUN/'selection.json',proposal)
 print('STAGED',len(ledger),'selection SHA',sha(c.RUN/'selection.json'),flush=True)
else:raise ValueError(MODE)
