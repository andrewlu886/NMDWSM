import collect6 as c
from pathlib import Path
import re,hashlib,sys
search=c.read(c.RUN/'image-search-links-01.json');used_groups=set(c.read(c.RUN/'used-source-groups.json'));out=[];excluded=[]
for p in c.read(c.RUN/sys.argv[1]):
 if p['status']!='public-page':continue
 u=p['sourceUrl'];host=c.urlsplit(u).netloc.removeprefix('www.');html=c.normalize(Path(p['pagePath']).read_text('utf-8',errors='replace'));urls=[];owner=None
 if 'kleinanzeigen.de' in host:
  urls=[x for x in p['imageUrls'] if '/prod-ads/images/' in x]
  owner=re.search(r'href="([^"<>]*s-bestandsliste[^"<>]*userId=\d+[^"<>]*)',html)
 elif 'willhaben.at' in host:
  urls=[x for x in p['imageUrls'] if '/mmo/' in x and not any(y in x for y in ['thumb','hoved'])]
  owner=re.search(r'href="([^"<>]*(?:verkaeuferprofil|userprofile|anbieter|verkauferprofil)[^"<>]*)',html)
 elif 'auctions.yahoo.co.jp' in host:urls=[x for x in p['imageUrls'] if x.startswith('https://auctions.c.yimg.jp/')]
 elif 'ptt.cc' in host:urls=[x for x in p['imageUrls'] if 'imgur.com/' in x]
 else:
  for x in search:
   if c.key(x['sourceUrl'])==c.key(u) and (x['imageUrl'] in html or c.urlsplit(x['imageUrl']).path in html):urls.append(x['imageUrl'])
  if 'computerbase.de/forum' in u:urls.extend(x for x in p['imageUrls'] if '/forum/attachments/' in x)
  if 'pcmasters' in host:urls.extend(x for x in p['imageUrls'] if '/original/' in x)
  if 'techenclave' in host:urls.extend(x for x in p['imageUrls'] if '/original/' in x)
 group=host;ownerhash=None
 if owner:ownerhash=hashlib.sha256(c.urljoin(u,owner[1]).encode()).hexdigest();group=host+':public-owner:'+ownerhash[:16]
 if 'paymore' in host:group='PayMore-all-stores'
 if 'hdyytechnology' in u:group='HDYYTechnology-all-language-sites'
 if any(x in host for x in ['tomshardware.com','pcgamer.com','techradar.com']):group='FuturePublishing'
 if ownerhash and group in used_groups:
  excluded.append({'id':p['id'],'sourceUrl':u,'reason':'Previously documented photographic owner/source group','sourceGroup':group});continue
 # Whole-domain conservative groups can be reused only as new photos/units, flagged for review.
 for i,x in enumerate(list(dict.fromkeys(urls))[:4]):
  out.append({'id':p['id'].replace('h6p','h6b')+'-i'+str(i+1).zfill(2),'label':p.get('label','unknown'),'stratumHint':p.get('stratumHint'),'sourceUrl':u,'sourceDomain':host,'sourceGroup':group,'sourceGroupEvidence':'Public profile plus human photographic-environment review required' if ownerhash else 'Conservative whole domain; photographer not established','publicProfileLinkSha256':ownerhash,'previousSourceGroupSeen':group in used_groups,'imageUrl':x,'sourcePageVerified':True,'imageToPageMatchVerified':True,'imageToPageVerification':'Exact immutable asset URL/path present in saved public HTML','pageSha256':p['pageSha256'],'pagePath':p['pagePath'],'titleHint':p.get('titleHint') or p.get('pageTitle')})
c.save(c.RUN/sys.argv[2],out);c.save(c.RUN/(Path(sys.argv[2]).stem+'-excluded-sources.json'),excluded)
print('images',len(out),'groups',len({r['sourceGroup'] for r in out}),'old owners excluded',len(excluded),flush=True)
