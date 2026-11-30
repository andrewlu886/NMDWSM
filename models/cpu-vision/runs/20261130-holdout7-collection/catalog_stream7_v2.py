import collect7 as c
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor,as_completed
from urllib.parse import urljoin
import re,sys,hashlib,json
class Links(HTMLParser):
 def __init__(self):super().__init__();self.cur=None;self.items=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and a.get('href'):self.cur={'href':a['href'],'texts':[]}
  elif self.cur and tag=='img' and a.get('alt'):self.cur['texts'].append(a['alt'])
 def handle_data(self,s):
  if self.cur:self.cur['texts'].append(s)
 def handle_endtag(self,tag):
  if tag=='a' and self.cur:self.items.append(self.cur);self.cur=None
rows=c.read(sys.argv[1]);directory=c.RUN/'catalog-records';directory.mkdir(exist_ok=True)
def one(r):
 cached=directory/(hashlib.sha256(r['sourceUrl'].encode()).hexdigest()[:16]+'.json')
 if cached.exists():return c.read(cached)
 try:
  b,u,ct,status=c.get(r['sourceUrl']);p=Links();p.feed(b.decode('utf-8','replace'));used=set(c.read(c.RUN/'used-source-keys.json'));out=[];seen=set()
  for x in p.items:
   a=urljoin(u,x['href']).split('#')[0]
   if re.search(r['itemPattern'],a) and a not in seen and c.key(a) not in used:
    seen.add(a);out.append({'sourceUrl':a,'titleHint':' '.join(x['texts'])[:400],'labelHint':r.get('label'),'stratumHint':r.get('stratumHint'),'discoveryPage':u})
  res={**r,'httpStatus':status,'pageSha256':hashlib.sha256(b).hexdigest(),'items':out[:60]}
 except Exception as e:res={**r,'items':[],'error':str(e)}
 c.save(directory/(hashlib.sha256(r['sourceUrl'].encode()).hexdigest()[:16]+'.json'),res)
 return res
out=[]
with ThreadPoolExecutor(max_workers=4) as ex:
 for i,f in enumerate(as_completed([ex.submit(one,r) for r in rows]),1):
  x=f.result();out.append(x)
  if i%10==0:print('catalog pages',i,'/',len(rows),'new listing links',sum(len(r['items']) for r in out),flush=True)
c.save(sys.argv[2],out);c.logblocked();print('finished catalogs',len(out),'new links',sum(len(r['items']) for r in out),flush=True)
