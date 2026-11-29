"""Provisional human-candidate count only, not frozen selection or model evaluation."""
import collect6 as c
import collections,random,sys
outname=sys.argv[1]
rs={}
for p in sorted(c.RUN.glob('human-review-*.json')):
 for r in c.read(p):
  if r.get('status','').startswith('eligible'):rs[r['id']]={**r,'humanReviewRecord':str(p)}
rows=list(rs.values());random.Random(2026112906).shuffle(rows)
rows.sort(key=lambda r:(r['stratum']!='main',r.get('origin')!='holdout5-unselected-pool',r.get('reviewBorderline',False)))
oldids=c.read(c.RUN/'documentary-identities.json')
reasons={};eligible=[];source=collections.Counter();unit=collections.Counter();models=collections.Counter();bucket=collections.Counter();thumbs=[]
maincount=0
for r in rows:
 why=[]
 if r.get('dedup',{}).get('matches'):why.append('Historical reference fingerprint match')
 if r['id']=='h6b03-006-i01':why.append('Pending exact source identity resolution')
 rd=r.get('reading') or {};tokens=[(k,str(v).upper()) for k,v in rd.items() if k.lower() in ['fpo','serial'] and isinstance(v,str) and len(v)>=7 and rd.get(k+'Certain',True)]
 hits=[]
 for k,t in tokens:
  for o in oldids:
   if '20261128-holdout5-collection' in o['record'] and r.get('origin')=='holdout5-unselected-pool':continue
   if t in c.json.dumps([o.get('reading'),o.get('unitGroup')],ensure_ascii=False).upper():hits.append({'token':t,'record':o['record'],'unitGroup':o.get('unitGroup')})
 if hits:why.append('Documented old identity hit')
 # A known old-dataset FPO read on the physical CPU.
 if rd.get('fpo')=='X228L650':why.append('Old reference CPU FPO X228L650')
 listing=c.key(r['sourceUrl']);group=r.get('unitGroup') or 'listing:'+listing
 r['provisionalIdentityAudit']={'tokens':tokens,'hits':hits};r['sameListingKey']=listing
 if source[r['sourceGroup']]>=2:why.append('Source group maximum2')
 if unit[group]>=2:why.append('Unit maximum2')
 b=r['evaluationBucket'];stratum=r['stratum'];core=stratum=='main' and not r.get('reviewBorderline')
 if core and maincount>=100:why.append('Main quota100 reached')
 if stratum=='main' and models[r.get('label')]>=2:why.append('Main model maximum2')
 if stratum!='main' and bucket[stratum]>=30:why.append('Challenge stratum quota30 reached')
 if not why:
  h,t=c.fp(r['cachePath'])
  for o,ot in thumbs:
   d=(int(h['dHash'],16)^int(o['dHash'],16)).bit_count()
   if h['sha256']==o['sha256'] or h['pixelHash']==o['pixelHash'] or (d<=8 and float(c.np.abs(t-ot).mean())<18):why.append('Provisional chosen-image near duplicate:'+o['id']);break
  if not why:thumbs.append(({**h,'id':r['id']},t))
 if why:reasons[r['id']]=why;continue
 eligible.append(r);source[r['sourceGroup']]+=1;unit[group]+=1
 if stratum=='main':models[r.get('label')]+=1
 else:bucket[stratum]+=1
 if core:maincount+=1
stats={'mainCore':maincount,'mainBorderline':sum(x['stratum']=='main' and x.get('reviewBorderline',False) for x in eligible),'challenge':dict(bucket),'mainCategories':dict(collections.Counter(x['category'] for x in eligible if x['stratum']=='main' and not x.get('reviewBorderline'))),'mainModels':len({x['label'] for x in eligible if x['stratum']=='main' and not x.get('reviewBorderline')}),'reuse':sum(x.get('origin')=='holdout5-unselected-pool' for x in eligible),'maxSourceGroup':max(source.values(),default=0),'mainCoreRemaining':max(0,100-maincount),'challengeRemaining':{s:max(0,30-bucket[s]) for s in ['nonCpu','notLegibleSupportedCpu','unsupportedCpu']}}
c.save(c.RUN/outname,{'status':'provisional-before-final-review-audit','protocolPath':str(c.RUN/'protocol-v2.json'),'frozen':False,'eligibleForModelRun':False,'stats':stats,'items':eligible,'excludedOrReserve':reasons})
print(c.json.dumps(stats,ensure_ascii=False,indent=2));print('Identity hits',[(k,v) for k,v in reasons.items() if 'Documented old identity hit' in v])
