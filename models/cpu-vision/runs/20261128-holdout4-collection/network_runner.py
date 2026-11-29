"""Throttled ordinary GETs, with task-long circuit break on rate limits/challenges."""
import sys,time,threading,re,hashlib,json,urllib.request,urllib.error
from urllib.parse import urlsplit,quote,urljoin
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
import collect as c
locks={};last={};guard=threading.Lock()
blocked={'paypayfleamarket.yahoo.co.jp'} # 429 observed during batch02; do not retry this task.
def safe_get(u,limit=20_000_000):
 host=urlsplit(u).hostname
 with guard:lock=locks.setdefault(host,threading.Lock())
 with lock:
  assert host not in blocked,'Host stopped after access/rate-limit response; no bypass'
  gap=0.8 if any(s in host for s in ['mercdn','yimg']) else 2.5
  time.sleep(max(0,gap-(time.monotonic()-last.get(host,0))))
  try:
   req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*'})
   with urllib.request.urlopen(req,timeout=25) as r:
    b=r.read(limit+1);assert len(b)<=limit
    if 'html' in r.headers.get('Content-Type',''):
     t=b[:400000].decode('utf-8','replace').lower()
     if any(x in t for x in ['cf-chl-platform','verify you are human','captcha-container','recaptcha-challenge','just a moment...']):
      blocked.add(host);raise ValueError('Verification challenge; host stopped, no bypass')
    return b,r.url,r.headers.get('Content-Type',''),r.status
  except urllib.error.HTTPError as e:
   if e.code in (401,403,429):blocked.add(host)
   raise
  finally:last[host]=time.monotonic()
c.get=safe_get
class MercLinks(HTMLParser):
 def __init__(self):super().__init__();self.current=None;self.rows=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and re.match(r'(?:https://jp.mercari.com)?/(?:en/)?item/m\d+',a.get('href','')):self.current={'href':a['href'],'text':[]}
  elif self.current and tag=='img' and a.get('alt'):self.current['text'].append(a['alt'])
 def handle_data(self,s):
  if self.current:self.current['text'].append(s)
 def handle_endtag(self,tag):
  if tag=='a' and self.current:self.rows.append(self.current);self.current=None
def search(label):
 term=re.sub(r'^R([3579])-',r'Ryzen \1 ',label).replace('-',' ')
 u='https://jp.mercari.com/search?keyword='+quote(term)
 try:
  b,final,ct,code=safe_get(u);p=MercLinks();p.feed(b.decode('utf-8','replace'))
  used=set(c.read(c.RUN/'used-source-keys.json'));seen=set();rows=[]
  short=label.split('-')[-1] if not label.startswith('Ultra') else label.split(' ',2)[-1]
  pat=re.compile(r'(?<![a-z0-9])'+re.escape(short).replace(r'\ ',r'\s*')+r'(?![a-z0-9])',re.I)
  for x in p.rows:
   title=' '.join(x['text']);url=urljoin(final,x['href']).replace('/en/item/','/item/').split('?')[0]
   if url in seen or c.key(url) in used or not pat.search(title):continue
   if any(w in title.lower() for w in ['ゲーミング','デスクトップ','gaming','自作pc','パソコン','空箱','空き箱','箱のみ','ジャンク','ガレリア','マザーボード','マザボ','galleria','dell ','hp ','lenovo','acer ']):continue
   seen.add(url);rows.append({'model':label,'sourceUrl':url,'discoveredFrom':u})
  return {'model':label,'searchUrl':u,'httpStatus':code,'searchSha256':hashlib.sha256(b).hexdigest(),'matchingNewPages':rows[:6],'matchedCount':len(rows),'anchorCount':len(p.rows)}
 except Exception as e:return {'model':label,'searchUrl':u,'error':str(e),'matchingNewPages':[]}
if __name__=='__main__':
 action,inp,out=sys.argv[1:4]
 if action=='search':
  with ThreadPoolExecutor(max_workers=2) as pool:rows=list(pool.map(search,c.read(inp)))
  c.save(out,rows);print(json.dumps([{'model':r['model'],'pages':len(r['matchingNewPages']),'anchors':r.get('anchorCount'),'error':r.get('error'),'first':r['matchingNewPages'][:1]} for r in rows],ensure_ascii=False))
 else:{'discover':c.discover,'fetch':c.fetch}[action](inp,out)
 if blocked-{'paypayfleamarket.yahoo.co.jp'}:
  c.save(c.RUN/('network-stopped-'+str(time.time_ns())+'.json'),{'hosts':sorted(blocked),'noBypass':True})
