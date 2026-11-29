import collect5 as c
from urllib.parse import quote
import random,re
labels=c.read(c.REPO/'models/cpu-vision/metadata.json')['labels'];random.Random(2026112805).shuffle(labels)
jobs=[]
for l in labels[:36]:
 term=re.sub(r'^R([3579])-','Ryzen ',l).replace('-',' ')
 jobs.append({'label':l,'sourceUrl':'https://www.kleinanzeigen.de/s-multimedia-elektronik/'+quote(term.lower().replace(' ','-'),safe='')+'/k0c161','itemPattern':'/s-anzeige/'})
for l in labels[36:48]:
 term=re.sub(r'^R([3579])-','Ryzen ',l).replace('-',' ')
 jobs.append({'label':l,'sourceUrl':'https://www.willhaben.at/iad/kaufen-und-verkaufen/marktplatz?keyword='+quote(term),'itemPattern':'/iad/kaufen-und-verkaufen/d/'})
for term in ['CPU','Ryzen','Intel','處理器']:
 jobs.append({'label':'unknown','sourceUrl':'https://www.ptt.cc/bbs/HardwareSale/search?q='+quote(term),'itemPattern':'/bbs/HardwareSale/M\\.'})
c.save(c.RUN/'catalog-input-02.json',jobs)
z=c.read(c.RUN/'pages-01-network.json');t=c.Path(next(r['pagePath'] for r in z if r['id']=='h5p01-16')).read_text('utf-8')
print('Public profile URLs:',re.findall(r'href="([^"]*(?:userId|bestandsliste)[^"]*)',t))
print('catalog jobs',len(jobs))
