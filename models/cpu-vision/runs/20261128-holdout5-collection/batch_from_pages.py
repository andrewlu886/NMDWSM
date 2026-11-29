from pathlib import Path
import sys,re
import collect5 as c
rows=[]
for p in c.read(sys.argv[1]):
 if p.get('status')!='public-page':continue
 urls=p['imageUrls'];host=c.urlsplit(p['sourceUrl']).netloc
 if 'pcmasters' in host:urls=[u for u in urls if '/original/' in u and '12700' in u and not u.endswith('.png')]
 elif 'willhaben' in host:urls=[u for u in urls if '/mmo/' in u and not any(w in u for w in ['thumb','hoved'])]
 elif 'allegro' in host:urls=[u for u in urls if 'allegroimg' in u]
 elif 'auctions.yahoo' in host:urls=[u for u in urls if u.startswith('https://auctions.c.yimg.jp/')]
 elif 'techenclave' in host:urls=[u for u in urls if '/original/' in u and u.endswith('.jpeg')]
 elif 'kleinanzeigen' in host:urls=[u for u in urls if '/prod-ads/images/' in u]
 else:continue
 for i,u in enumerate(urls):
  rows.append({'id':p['id'].replace('h5p','h5b')+'-i'+str(i+1).zfill(2),'label':p['label'],'sourceUrl':p['sourceUrl'],'sourceDomain':p['sourceDomain'],'imageUrl':u,'sourcePageVerified':True,'imageToPageMatchVerified':True,'pageSha256':p['pageSha256'],'pagePath':p['pagePath'],'imageToPageVerification':'Exact URL present in saved public HTML','sourceGroup':c.urlsplit(p['sourceUrl']).netloc.removeprefix('www.')})
c.save(sys.argv[2],rows)
print(len(rows))
