import collect5 as c
from urllib.parse import quote
from collections import Counter
import random,re
labels=c.read(c.REPO/'models/cpu-vision/metadata.json')['labels'];random.Random(2026112805).shuffle(labels)
jobs=[]
for l in labels[36:]:
 term=re.sub(r'^R([3579])-','Ryzen ',l).replace('-',' ')
 jobs.append({'label':l,'sourceUrl':'https://www.kleinanzeigen.de/s-multimedia-elektronik/'+quote(term.lower().replace(' ','-'),safe='')+'/k0c161','itemPattern':'/s-anzeige/'})
for l in ['i7-8700K','i7-9700K','i5-10400F','i5-11400F','i7-11700K','Ryzen 7 3700X','Ryzen 9 5950X','Ryzen 5 2600','i3-12100F','Intel Kuehler','AMD Kuehler','DDR4 RAM','GTX 1070','SATA SSD']:
 jobs.append({'label':l,'stratumHint':'challenge','sourceUrl':'https://www.kleinanzeigen.de/s-multimedia-elektronik/'+quote(l.lower().replace(' ','-'),safe='')+'/k0c161','itemPattern':'/s-anzeige/'})
c.save(c.RUN/'catalog-input-03.json',jobs)
done={c.key(r['sourceUrl']) for p in c.RUN.glob('pages-*.json') for r in c.read(p)}
used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();rows=[]
bad=['ebay.','shopee.','olx.','carousell.','pccomponentes.','amazon.','youtube.','youtube/','ubbcentral','festima.','incl.com','headtopics','ofzenandcomputing','polymerdatabase','marymahoneys','hommel-shop','advancedresources','pompy.fr','mountainskillsacademy','trinitylansdale','cloture-carrelage','deafnyc','independenttourist','medicaidinnovation','ciaoceramics','chrispyrate','remedygroup']
for p in c.RUN.glob('search-label-*.json'):
 for r in c.read(p).get('items',[]):
  u=r['sourceUrl'];k=c.key(u);host=c.urlsplit(u).netloc.removeprefix('www.')
  if k in used or k in done or k in seen or host in c.blocked or 'www.'+host in c.blocked or any(s in host for s in bad):continue
  if any(s in r['imageUrl'] for s in ['u-mercari-images.mercdn.net']) and 'mercari.com' not in host:continue
  seen.add(k);rows.append({'id':'h5p04-'+str(len(rows)+1).zfill(3),'label':r['labelHint'],'sourceUrl':u,'discoveryRecord':str(p)})
c.save(c.RUN/'pages-input-04.json',rows)
print('new catalogs',len(jobs),'new public detail pages',len(rows),'domains',len({c.urlsplit(r['sourceUrl']).netloc for r in rows}))
