import collect6 as c
import re,random
from urllib.parse import quote
labels=[r['label'] for r in c.read(c.RUN/'protocol.json')['labelQuotas']]
rng=random.Random(2026112906+4);rng.shuffle(labels)
jobs=[]
for l in labels:
 term=re.sub(r'^R([3579])-',r'ryzen \1 ',l).replace('-',' ').replace('Ultra','core ultra')
 jobs.append({'label':l,'sourceUrl':'https://www.kleinanzeigen.de/s-pc-zubehoer-software/'+quote(term.lower().replace(' ','-'),safe='')+'/k0c225','itemPattern':'/s-anzeige/','stratumHint':'main'})
c.save(c.RUN/'catalog-input-04.json',jobs)
print('component category searches',len(jobs))
