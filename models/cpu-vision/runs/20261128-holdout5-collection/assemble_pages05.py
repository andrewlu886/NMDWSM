import collect5 as c
from collections import Counter
import re
done={c.key(r['sourceUrl']) for p in c.RUN.glob('pages-*.json') for r in c.read(p)}
used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();counts=Counter();rows=[]
jobs={r['sourceUrl']:r for r in c.read(c.RUN/'catalog-input-03.json')}
for cat in c.read(c.RUN/'catalog-03.json'):
 hint=cat.get('label','unknown');challenge=jobs.get(cat['sourceUrl'],{}).get('stratumHint')=='challenge'
 for r in cat['items']:
  u=r['sourceUrl'];k=c.key(u)
  if k in done or k in used or k in seen or '-225-' not in u:continue
  if re.search(r'ankauf|wir.kaufen|gesuch|suche|konvolut|gaming.pc|gaming-pc|komplett.pc|mainboard-bundle',u,re.I):continue
  if counts[hint]>=6:continue
  counts[hint]+=1;seen.add(k);rows.append({'id':'h5p05-'+str(len(rows)+1).zfill(3),'label':hint,'stratumHint':'challenge' if challenge else 'main','sourceUrl':u,'discoveryRecord':str(c.RUN/'catalog-03.json')})
c.save(c.RUN/'pages-input-05.json',rows)
print('new pages',len(rows),'hints',dict(counts),'challenge',sum(r['stratumHint']=='challenge' for r in rows),flush=True)
