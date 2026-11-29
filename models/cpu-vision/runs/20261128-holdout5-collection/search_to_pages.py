import sys,re,json
from pathlib import Path
import collect5 as c
rows=[];seen=set();images=[]
for p in c.RUN.glob(sys.argv[1]):
 t=c.read(p)
 if not isinstance(t,str):continue
 for b in t.split('--------------------------------------------------------------------------------'):
  m=re.search(r'^.*?\((https?://[^\n]+)\)\s*\n',b.strip());im=re.search(r'Image URL: (https?://[^\n]+?)(?:#|\n|$)',b)
  if not(m and im):continue
  u=m[1];asset=im[1]
  if any(x in u for x in ['youtube.com','ebay.','shopee.','easycorte.','haraj.com.sa/en/tags/']):continue
  images.append({'sourceUrl':u,'imageUrl':asset,'discoveryRecord':str(p)})
  if u not in seen:seen.add(u);rows.append({'id':sys.argv[2]+'-'+str(len(rows)+1).zfill(3),'label':'unknown-until-human-review','sourceUrl':u})
c.save(c.RUN/(sys.argv[2]+'-pages-input.json'),rows);c.save(c.RUN/(sys.argv[2]+'-images-discovered.json'),images)
print(json.dumps(rows,ensure_ascii=False))
