import collect5 as c
from collections import Counter
import re
used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();rows=[];counts=Counter()
done={c.key(r['sourceUrl']) for p in c.RUN.glob('pages-*.json') for r in c.read(p)}
def add(r,hint,kind):
 u=r['sourceUrl'];k=c.key(u)
 if k in used or k in done or k in seen:return
 host=c.urlsplit(u).netloc.removeprefix('www.')
 if host in c.blocked or any(s in host for s in ['ebay.','shopee.','olx.','carousell.','pccomponentes.','amazon.','polymerdatabase','marymahoneys','hommel-shop']):return
 if counts[hint]>=6 and kind=='catalog':return
 seen.add(k);counts[hint]+=1;rows.append({'id':'h5p03-'+str(len(rows)+1).zfill(3),'label':hint,'sourceUrl':u,'discoveryRecord':kind})
for cat in c.read(c.RUN/'catalog-02.json'):
 for r in cat['items']:
  title=r.get('titleHint','');u=r['sourceUrl']
  if 'kleinanzeigen' in u:
   if '-225-' not in u or re.search(r'ankauf|wir.kaufen|gesuch|suche|mainboard|motherboard|bundle|konvolut|gaming.pc',u,re.I):continue
  elif 'willhaben' in u:
   if re.search(r'gaming-pc|gaming-computer|geforce|rtx-|felgen|wheelworld|mbdesign|mainboard|laptop|notebook|lenovo|auspuff|raeder',u,re.I):continue
  elif 'ptt.cc' in u:
   if '[賣/' not in title or not re.search(r'CPU|處理器|Ryzen|Intel|[Rr][3579]-?\d{4}|[iI][3579]-?\d{4,5}',title):continue
  add(r,cat.get('label','unknown'),'catalog')
for p in c.RUN.glob('search-label-*.json'):
 for r in c.read(p).get('items',[]):add(r,r['labelHint'],str(p))
for p in c.RUN.glob('image-search-0[67]-*.json'):
 raw=c.read(p)
 if not isinstance(raw,str):continue
 for b in raw.split('--------------------------------------------------------------------------------'):
  m=re.search(r'^.*?\((https?://[^\n]+)\)\s*\n',b.strip())
  if m:add({'sourceUrl':m[1]},'unknown',str(p))
c.save(c.RUN/'pages-input-03.json',rows)
print('pages',len(rows),'domains',dict(Counter(c.urlsplit(r['sourceUrl']).netloc for r in rows)))
