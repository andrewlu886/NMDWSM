"""Download search-discovered originals only after public page/image association."""
import sys,re,json,html,hashlib,io,time
from pathlib import Path
from urllib.parse import urlsplit,unquote
from concurrent.futures import ThreadPoolExecutor
import collect as c
import network_runner as net
for p in c.RUN.glob('network-stopped-*.json'):
 net.blocked.update(c.read(p)['hosts'])
def canon(u):
 z=urlsplit(u)
 if re.match(r'(?:www\.)?ebay\.',z.netloc):
  m=re.search(r'/(itm|p)/(?:[^/]+/)?(\d+)',z.path)
  if m:return 'ebay/'+m[1]+'/'+m[2]
 if 'mercari.com' in z.netloc:
  m=re.search(r'/item/(m\d+)',z.path)
  if m:return 'mercari/'+m[1]
 return c.key(u)
def normalize(t):
 t=html.unescape(t).replace('\\/','/')
 for a,b in [('\\u002F','/'),('\\u002f','/'),('\\u0026','&'),('\\u003A',':')]:t=t.replace(a,b)
 return t
def verify(inp,out):
 used={canon(u) for u in c.read(c.RUN/'used-source-keys.json')}
 # Rebuild from full URLs too, including international eBay aliases.
 pp=c.read(c.REPO/'models/cpu-vision/runs/20261127-holdout3-selection/provenance-recovered.json')['sources']
 used.update(canon(u) for us in pp.values() for u in us)
 rows=c.read(inp);groups={}
 for r in rows:groups.setdefault(r['sourceUrl'],[]).append(r)
 def one(pair):
  u,rows=pair
  if canon(u) in used:return [{**r,'status':'excluded-used-source'} for r in rows]
  try:
   b,final,ct,code=net.safe_get(u);t=normalize(b.decode('utf-8','replace'))
   assert not re.search(r'/(login|signin)(/|\?|$)',urlsplit(final).path,re.I),'Login redirected; skipped'
   result=[]
   for r in rows:
    image=r['imageUrl'];z=urlsplit(image);asset=z.path.rstrip('/').split('/')[-1]
    # Exact image URL or an identical asset path already published in public HTML.
    matched=image in t or (len(asset)>13 and z.path in t)
    # eBay uses multiple sizes for the same immutable image ID in its public gallery.
    if not matched and 'ebayimg.com' in image:
     m=re.search(r'/images/g/([^/]+)/',image);matched=bool(m and m[1] in t)
    # Shopify image width is a public display-size parameter; immutable file path is unchanged.
    result.append({**r,'status':'public-page-image-confirmed' if matched else 'image-association-unverified','sourcePageVerified':True,'imageToPageMatchVerified':matched,'sourcePageSha256':hashlib.sha256(b).hexdigest(),'pageHttpStatus':code,'finalSourceUrl':final,'noLoginOrChallengeBypass':True})
   return result
  except Exception as e:return [{**r,'status':'unavailable','error':str(e)} for r in rows]
 with ThreadPoolExecutor(max_workers=3) as pool:res=[r for rs in pool.map(one,groups.items()) for r in rs]
 c.save(out,res)
 print(json.dumps([{'id':r['id'],'model':r['model'],'status':r['status'],'error':r.get('error')} for r in res],ensure_ascii=False))
 if net.blocked-{'paypayfleamarket.yahoo.co.jp'}:c.save(c.RUN/('network-stopped-'+str(time.time_ns())+'.json'),{'hosts':sorted(net.blocked),'noBypass':True})
if __name__=='__main__':verify(*sys.argv[1:3])
