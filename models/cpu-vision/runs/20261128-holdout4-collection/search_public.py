"""Discover links from ordinary public search HTML, never private endpoints."""
import sys,re,json,hashlib,urllib.parse
from html.parser import HTMLParser
from concurrent.futures import ThreadPoolExecutor
from collect import RUN,get,key,read,save
class Links(HTMLParser):
 def __init__(self):super().__init__();self.current=None;self.rows=[]
 def handle_starttag(self,tag,attrs):
  a=dict(attrs)
  if tag=='a' and re.match(r'(?:https://paypayfleamarket.yahoo.co.jp)?/item/[a-z][0-9]+',a.get('href','')):self.current={'href':a['href'],'text':[]}
  elif self.current and tag=='img' and a.get('alt'):self.current['text'].append(a['alt'])
 def handle_data(self,s):
  if self.current:self.current['text'].append(s)
 def handle_endtag(self,tag):
  if tag=='a' and self.current:self.rows.append(self.current);self.current=None
def term(label):
 return re.sub(r'^R([3579])-',r'Ryzen \1 ',label).replace('-',' ')
def one(label):
 u='https://paypayfleamarket.yahoo.co.jp/search/'+urllib.parse.quote(term(label),safe='')
 try:
  b,final,ct,code=get(u);t=b.decode('utf-8','replace')
  assert not any(w in t.lower() for w in ['cf-chl-platform','verify you are human','captcha-container']),'Verification challenge; stop'
  p=Links();p.feed(t);rows=[];used=set(read(RUN/'used-source-keys.json'));seen=set()
  short=label.split('-')[-1] if not label.startswith('Ultra') else label.replace('Ultra ','').split(' ',1)[-1]
  short=short.replace('-PRO','')
  patt=re.compile(r'(?<![a-z0-9])'+re.escape(short).replace(r'\ ',r'\s*')+r'(?![a-z0-9])',re.I)
  for z in p.rows:
   title=' '.join(z['text']);url=urllib.parse.urljoin(final,z['href']).split('?')[0]
   if url in seen or key(url) in used or not patt.search(title):continue
   if any(w in title.lower() for w in ['ゲーミングpc','デスクトップ','gaming pc','自作pc','パソコン','空箱','空き箱','箱のみ','ジャンク','ryzen搭載']):continue
   seen.add(url);rows.append({'model':label,'sourceUrl':url,'discoveredFrom':u})
  return {'model':label,'searchUrl':u,'httpStatus':code,'searchSha256':hashlib.sha256(b).hexdigest(),'matchingNewPages':rows[:6],'matchedCount':len(rows)}
 except Exception as e:return {'model':label,'searchUrl':u,'error':str(e),'matchingNewPages':[]}
if __name__=='__main__':
 with ThreadPoolExecutor(max_workers=3) as pool:rows=list(pool.map(one,read(sys.argv[1])))
 save(sys.argv[2],rows)
 print(json.dumps(rows,ensure_ascii=False),flush=True)
