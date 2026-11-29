import collect6 as c
from urllib.parse import quote
import random,re,json
missing=c.read(c.RUN.parent/'20261128-holdout5-collection/missing-by-label-v2.json');rng=random.Random(2026112906);rng.shuffle(missing)
jobs=[]
for q in missing[:35]:
 l=q['label'];term=re.sub(r'^R([3579])-','Ryzen ',l).replace('-',' ')
 jobs.append({'label':l,'sourceUrl':'https://www.willhaben.at/iad/kaufen-und-verkaufen/marktplatz?keyword='+quote(term),'itemPattern':'/iad/kaufen-und-verkaufen/d/','stratumHint':'main'})
for term in ['CPU','Ryzen','Intel','處理器']:
 jobs.append({'label':'unknown','sourceUrl':'https://www.ptt.cc/bbs/HardwareSale/search?q='+quote(term),'itemPattern':'/bbs/HardwareSale/M\\.','stratumHint':'main'})
c.save(c.RUN/'catalog-input-02.json',jobs)
# Preserve the exact search output; extract page/image links only as discovery hints.
search=[]
for p in c.RUN.glob('image-search-*.json'):
 d=c.read(p);raw=d if isinstance(d,str) else d.get('raw','')
 if not isinstance(raw,str):raw=json.dumps(raw)
 for m in re.finditer(r'(?m)^([^\n]+)\((https?://[^\n]+)\)\n[^\n]*\nImage URL: (https?://[^\n]+)',raw):
  search.append({'sourceUrl':m[2],'imageUrl':m[3].split('#')[0],'titleHint':m[1].strip(),'discoveryRecord':str(p)})
c.save(c.RUN/'image-search-links-01.json',search)
used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();rows=[]
for x in search:
 u=x['sourceUrl'];k=c.key(u);host=c.urlsplit(u).netloc.lower()
 if k in used or k in seen or any(z in host for z in ['polymerdatabase','travelstall','festima','ebay.','shopee.','olx.','youtube.','pccomponentes.']):continue
 if 'mercdn' in x['imageUrl'] and 'mercari' not in host:continue
 seen.add(k);rows.append({'id':'h6p01-'+str(len(rows)+1).zfill(3),'label':'unknown','sourceUrl':u,'discoveryRecord':x['discoveryRecord'],'titleHint':x['titleHint']})
c.save(c.RUN/'pages-input-01.json',rows)
print('Other catalogs',len(jobs),'image search associations',len(search),'new public pages',len(rows))
