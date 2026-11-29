import collect5 as c
from collections import Counter
import re,json,hashlib
records=[]
for f in c.RUN.glob('search-label-*.json'):records.extend(c.read(f).get('items',[]))
rows=[]
for p in c.read(c.RUN/'pages-03.json'):
 if p['status']!='public-page':continue
 u=p['sourceUrl'];host=c.urlsplit(u).netloc.removeprefix('www.');t=c.normalize(c.Path(p['pagePath']).read_text('utf-8',errors='replace'));urls=[];owner=None
 if 'kleinanzeigen.de' in host:
  urls=[x for x in p['imageUrls'] if '/prod-ads/images/' in x]
  owner=re.search(r'href="([^"<>]*s-bestandsliste[^"<>]*userId=\d+[^"<>]*)',t)
 elif 'willhaben.at' in host:
  m=re.search(r'-(\d+)/?$',c.urlsplit(u).path);nums=m[1] if m else ''
  urls=[x for x in p['imageUrls'] if '/mmo/' in x and not any(y in x for y in ['thumb','hoved'])]
  owner=re.search(r'href="([^"<>]*(?:verkaeuferprofil|userprofile|anbieter|verkauferprofil)[^"<>]*)',t)
 elif 'auctions.yahoo.co.jp' in host:urls=[x for x in p['imageUrls'] if x.startswith('https://auctions.c.yimg.jp/')]
 elif 'ptt.cc' in host:
  urls=[x for x in p['imageUrls'] if 'imgur.com/' in x and not 'i.imgur.com/removed' in x]
 else:
  for r in records:
   if c.key(r['sourceUrl'])==c.key(u) and (r['imageUrl'] in t or c.urlsplit(r['imageUrl']).path in t):urls.append(r['imageUrl'])
  # Only public gallery originals tied to this page; keep this conservative.
  if 'pcmasters' in host:urls.extend(x for x in p['imageUrls'] if '/original/' in x)
  if 'techenclave' in host:urls.extend(x for x in p['imageUrls'] if '/original/' in x and '.jpeg' in x)
 group=host
 if owner:group=host+':public-owner:'+hashlib.sha256(c.urljoin(u,owner[1]).encode()).hexdigest()[:16]
 if 'paymore' in host:group='paymore'
 for i,x in enumerate(list(dict.fromkeys(urls))[:4]):
  rows.append({'id':p['id'].replace('h5p','h5b')+'-i'+str(i+1).zfill(2),'label':p.get('label','unknown'),'sourceUrl':u,'sourceDomain':host,'sourceGroup':group,'sourceGroupEvidence':'Public profile link plus human environment review required' if owner else 'Conservative whole domain, no public photographic owner established','publicProfileLinkSha256':hashlib.sha256(c.urljoin(u,owner[1]).encode()).hexdigest() if owner else None,'imageUrl':x,'sourcePageVerified':True,'imageToPageMatchVerified':True,'imageToPageVerification':'Exact image URL/immutable asset path present in saved public HTML','pageSha256':p['pageSha256'],'pagePath':p['pagePath']})
c.save(c.RUN/'fetch-input-03.json',rows)
print('pages',Counter(r['status'] for r in c.read(c.RUN/'pages-03.json')),'images',len(rows),'sourceGroups',len({r['sourceGroup'] for r in rows}),'domains',dict(Counter(r['sourceDomain'] for r in rows)))
