import collect6 as c
import random,re
from collections import Counter
rng=random.Random(2026112906);seen=set();rows=[];retry=[]
for fn in ['catalog-01.json','catalog-02.json']:
 for r in c.read(c.RUN/fn):
  if 'No such file' in r.get('error',''):retry.append({k:v for k,v in r.items() if k not in ['items','error']});continue
  a=list(r.get('items',[]));rng.shuffle(a);kept=0
  for x in a:
   u=x['sourceUrl'];k=c.key(u);title=x.get('titleHint','')
   if k in seen or re.search(r'gaming[- ]?pc\b|gaming[- ]?rechner|komplett[- ]?pc|gaming[- ]?computer|vollst.ndig.*pc',title,re.I):continue
   seen.add(k);rows.append({'id':'h6p02-'+str(len(rows)+1).zfill(3),'sourceUrl':u,'label':r.get('label') or x.get('labelHint','unknown'),'stratumHint':r.get('stratumHint','main'),'titleHint':title,'discoveryPage':r['sourceUrl']})
   kept+=1
   if kept>=5:break
c.save(c.RUN/'pages-input-02.json',rows)
c.save(c.RUN/'catalog-input-03-retry-local.json',retry)
print('new public detail pages',len(rows),'labels',len({x['label'] for x in rows}),'catalog local-data retries',len(retry))
