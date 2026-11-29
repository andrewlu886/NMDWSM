import collect5 as c
from urllib.parse import quote,urljoin
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
import sys,re,json,hashlib
class Links(HTMLParser):
 def __init__(self):super().__init__();self.current=None;self.rows=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and a.get('href'):self.current={'href':a['href'],'text':[]}
  elif self.current and tag=='img' and a.get('alt'):self.current['text'].append(a['alt'])
 def handle_data(self,s):
  if self.current:self.current['text'].append(s)
 def handle_endtag(self,tag):
  if tag=='a' and self.current:self.rows.append(self.current);self.current=None
def one(row):
 try:
  b,u,ct,status=c.get(row['sourceUrl']);p=Links();p.feed(b.decode('utf-8','replace'));used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();rows=[]
  for r in p.rows:
   target=urljoin(u,r['href']).split('#')[0];text=' '.join(r['text'])
   if not re.search(row['itemPattern'],target) or target in seen or c.key(target) in used:continue
   seen.add(target);rows.append({'sourceUrl':target,'discoveryPage':u,'titleHint':text[:400],'labelHint':row.get('label')})
  return {**row,'httpStatus':status,'pageSha256':hashlib.sha256(b).hexdigest(),'items':rows[:60]}
 except Exception as e:return {**row,'error':str(e),'items':[]}
with ThreadPoolExecutor(max_workers=4) as pool:out=list(pool.map(one,c.read(sys.argv[1])))
c.save(sys.argv[2],out);c.logblocked()
print(json.dumps([{'url':r['sourceUrl'],'items':len(r['items']),'error':r.get('error'),'first':r['items'][:2]} for r in out],ensure_ascii=False),flush=True)
