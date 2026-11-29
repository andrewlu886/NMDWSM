import collect6 as c
import random,collections
rows=c.read(c.RUN/'reuse-h5-review.json');rng=random.Random(2026112906);rng.shuffle(rows)
quota={(x['label'],cat):x[cat] for x in c.read(c.RUN/'protocol.json')['labelQuotas'] for cat in ['散片','盒裝']}
counts=collections.Counter();source=collections.Counter();unit=collections.Counter();chosen=[]
for r in sorted(rows,key=lambda x:x.get('stratum')!='main'):
 s=r['stratum'];k=(r.get('label'),r.get('category'))
 if source[r['sourceGroup']]>=2 or unit[r['unitGroup']]>=2:continue
 if s=='main' and counts[k]>=quota.get(k,0):continue
 if s!='main' and sum(x['stratum']==s for x in chosen)>=30:continue
 chosen.append(r);counts[k]+=1;source[r['sourceGroup']]+=1;unit[r['unitGroup']]+=1
c.save(c.RUN/'reuse-native-priority.json',chosen)
print('priority',len(chosen),dict(collections.Counter(r['stratum'] for r in chosen)),flush=True)
print('main IDs',[(r['originalId'],r.get('label'),r['category']) for r in chosen if r['stratum']=='main'],flush=True)
