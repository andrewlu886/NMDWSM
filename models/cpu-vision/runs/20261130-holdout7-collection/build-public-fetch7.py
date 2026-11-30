import collect7 as c
from pathlib import Path
import sys,re,json,hashlib
rows=c.read(c.RUN/sys.argv[1]);byid={str(x.get('listingId')):x for x in rows};used=set(c.read(c.RUN/'used-source-keys.json'));groups=set(c.read(c.RUN/'used-source-groups.json'));out=[];exc=[]
for p in (c.RUN/'pages').glob('*.html'):
 t=p.read_text('utf-8',errors='replace');m=re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',t,re.S)
 if not m:continue
 d=json.loads(m[1]).get('props',{}).get('pageProps',{}).get('advertDetails')
 if not d or str(d['id'])not in byid:continue
 r=byid[str(d['id'])];u=r['sourceUrl'];own=re.search(r'href="([^"<>]*(?:verkaeuferprofil|userprofile|anbieter|verkauferprofil)[^"<>]*)',t)
 if own:
  ownerurl=c.urljoin(u,own[1]);oh=hashlib.sha256(ownerurl.encode()).hexdigest();sg='willhaben.at:public-owner:'+oh[:16]
 else:
  oh=hashlib.sha256(('https://www.willhaben.at/iad/kaufen-und-verkaufen/verkaeuferprofil/'+str(d['organisationDetails']['id'])).encode()).hexdigest();sg='willhaben.at:public-owner:'+oh[:16]
 if c.key(u)in used or sg in groups:
  exc.append({'id':r['id'],'sourceUrl':u,'reason':'previous-listing-or-source-group','sourceGroup':sg});continue
 for i,a in enumerate(d['advertImageList']['advertImage'][:4],1):
  out.append({**r,'id':r['id']+'-i'+str(i).zfill(2),'platform':'willhaben','sourceDomain':'willhaben.at','sourceGroup':sg,'publicOwnerHash':oh,'listingKey':'willhaben/'+str(d['id']),'pageTitle':d['description'],'sourcePageVerified':True,'imageToPageMatchVerified':True,'pagePath':str(p),'pageSha256':c.sha(p),'imageUrl':a['referenceImageUrl']})
c.save(c.RUN/sys.argv[2],out);c.save(c.RUN/(Path(sys.argv[2]).stem+'-excluded.json'),exc);print('images',len(out),'listings',len({r['listingKey']for r in out}),'old excluded',len(exc),flush=True)
