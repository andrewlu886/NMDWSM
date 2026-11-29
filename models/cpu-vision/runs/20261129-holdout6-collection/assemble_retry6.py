import collect6 as c
import random,re
rng=random.Random(2026112906);seen={c.key(x['sourceUrl']) for x in c.read(c.RUN/'pages-input-02.json')};rows=[]
for r in c.read(c.RUN/'catalog-03.json'):
 a=list(r.get('items',[]));rng.shuffle(a);n=0
 for x in a:
  if c.key(x['sourceUrl']) in seen or re.search(r'gaming[- ]?pc\b|gaming[- ]?rechner|komplett[- ]?pc|gaming[- ]?computer',x.get('titleHint',''),re.I):continue
  seen.add(c.key(x['sourceUrl']));rows.append({'id':'h6p03-'+str(len(rows)+1).zfill(3),'label':r.get('label','unknown'),'stratumHint':r.get('stratumHint','main'),'sourceUrl':x['sourceUrl'],'titleHint':x.get('titleHint'),'discoveryPage':r['sourceUrl']});n+=1
  if n>=5:break
c.save(c.RUN/'pages-input-03.json',rows);print('additional detail pages',len(rows),flush=True)
