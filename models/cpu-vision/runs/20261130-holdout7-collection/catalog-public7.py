"""Read public catalog HTML only; collect listing links and direct page gallery metadata. No inference."""
import collect7 as c
import json,re,hashlib,sys,random
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin,urlsplit,quote
def page(u):
 b,f,ct,st=c.get(u);p=c.RUN/'pages'/('public-'+hashlib.sha256(u.encode()).hexdigest()[:18]+'.html');p.parent.mkdir(exist_ok=True)
 if not p.exists():
  with p.open('xb')as h:h.write(b)
 return b.decode('utf-8','replace'),str(p),hashlib.sha256(b).hexdigest(),f
def one(r):
 try:
  t,p,h,f=page(r['sourceUrl']);links=[];host=urlsplit(f).hostname
  if host=='www.willhaben.at':
   d=json.loads(re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',t,re.S)[1])['props']['pageProps']
   if 'searchResult'in d:
    for a in d['searchResult']['advertSummaryList']['advertSummary']:
     at={x['name']:x['values'] for x in a['attributes']['attribute']}
     u='https://www.willhaben.at/iad/'+at['SEO_URL'][0] if 'SEO_URL'in at else next((x['uri']for x in a['contextLinkList']['contextLink']if x['id']=='iadShareLink'),None)
     if u:links.append({'sourceUrl':u,'listingId':a['id'],'titleHint':a['description'],'platform':'willhaben','catalogPath':p})
   elif 'advertDetails'in d:
    a=d['advertDetails'];owner=str(a['organisationDetails']['id']);sg='willhaben-owner:'+owner
    links=[{**r,'listingId':str(a['id']),'pageTitle':a['description'],'platform':'willhaben','sourceDomain':'willhaben.at','sourceGroup':sg,'sourcePageVerified':True,'imageToPageMatchVerified':True,'pagePath':p,'pageSha256':h,'imageUrls':[x['referenceImageUrl']for x in a['advertImageList']['advertImage']]}]
  elif host=='jp.mercari.com':
   ids=list(dict.fromkeys(re.findall(r'm\d{10,12}',t)))
   if '/item/'not in f:links=[{'sourceUrl':'https://jp.mercari.com/item/'+i,'listingId':i,'platform':'mercari','catalogPath':p}for i in ids]
   else:
    z=c.normalize(t).replace('\\"','"');item=f.split('/item/')[-1].split('?')[0];imgs=list(dict.fromkeys(re.findall(r'https://static\.mercdn\.net/item/detail/orig/photos/'+item+r'_\d+\.[a-z]+(?:\?\d+)?',z)))
    owners=re.findall(r'/user/profile/(\d+)',z);seller=re.findall(r'"seller"\s*:\s*\{\s*"id"\s*:\s*"?(\d+)',z)
    owner=(owners+seller)[0]if owners+seller else None
    links=[{**r,'listingId':item,'sourceDomain':'jp.mercari.com','sourceGroup':'mercari-owner:'+owner if owner else 'mercari-owner:unknown','pageTitle':re.search('<title>(.*?)</title>',z,re.S)[1],'sourcePageVerified':True,'imageToPageMatchVerified':True,'pagePath':p,'pageSha256':h,'imageUrls':imgs}]
  else:
   z=c.normalize(t);urls=list(dict.fromkeys(urljoin(f,x) for x in re.findall(r'href=["\x27]([^"\x27]+)["\x27]',z)))
   links=[{'sourceUrl':u,'platform':host,'catalogPath':p}for u in urls if re.search(r'/inzerat/\d+/',u)]
  return {'input':r,'status':'public','links':links,'pagePath':p}
 except Exception as e:return {'input':r,'status':'unavailable','error':str(e)}
if __name__=='__main__':
 rows=c.read(sys.argv[1])
 with ThreadPoolExecutor(max_workers=4)as ex:out=list(ex.map(one,rows))
 c.save(c.RUN/sys.argv[2],out);c.logblocked();print(json.dumps([{'url':r['input']['sourceUrl'],'status':r['status'],'count':len(r.get('links',[])),'error':r.get('error')}for r in out],ensure_ascii=False),flush=True)
