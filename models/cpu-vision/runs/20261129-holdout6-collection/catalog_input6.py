import collect6 as c
import random,re
from urllib.parse import quote
labels=c.read(c.REPO/'models/cpu-vision/metadata.json')['labels']
missing={r['label'] for r in c.read(c.RUN.parent/'20261128-holdout5-collection/missing-by-label-v2.json')}
rng=random.Random(2026112906);rng.shuffle(labels);labels.sort(key=lambda l:l not in missing)
jobs=[]
for l in labels:
 term=re.sub(r'^R([3579])-','Ryzen ',l).replace('-',' ')
 jobs.append({'label':l,'sourceUrl':'https://www.kleinanzeigen.de/s-multimedia-elektronik/'+quote(term.lower().replace(' ','-'),safe='')+'/k0c161','itemPattern':'/s-anzeige/','stratumHint':'main'})
for l in ['i7-10700K','i5-10600K','i5-9600K','i7-7700K','i7-6700K','Ryzen 5 1600','Ryzen 5 2600','Ryzen 7 2700X','Ryzen 5 3600X','Athlon 3000G','Pentium G4560','Celeron G5905','DDR3 RAM','DDR4 RAM','CPU Kuehler','Grafikkarte GTX 960','NVMe SSD']:
 jobs.append({'label':l,'sourceUrl':'https://www.kleinanzeigen.de/s-multimedia-elektronik/'+quote(l.lower().replace(' ','-'),safe='')+'/k0c161','itemPattern':'/s-anzeige/','stratumHint':'challenge'})
c.save(c.RUN/'catalog-input-01.json',jobs)
print('catalog jobs',len(jobs))
