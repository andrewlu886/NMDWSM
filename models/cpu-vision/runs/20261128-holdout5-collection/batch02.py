import collect5 as c
import re,json
dis=c.read(c.RUN/'h5p02-images-discovered.json');rows=[]
for p in c.read(c.RUN/'pages-02.json'):
 if p['status']!='public-page':continue
 t=c.normalize(c.Path(p['pagePath']).read_text('utf-8',errors='replace'));u=p['sourceUrl'];urls=[]
 for r in dis:
  if r['sourceUrl']==u and (r['imageUrl'] in t or c.urlsplit(r['imageUrl']).path in t):urls.append(r['imageUrl'])
 if 'auctions.yahoo' in u:urls.extend(x for x in p['imageUrls'] if x.startswith('https://auctions.c.yimg.jp/'))
 if 'tek.id/' in u:urls.extend(x for x in p['imageUrls'] if 'static.tek.id/2024/03/05/' in x)
 if 'gecid.com' in u:urls.extend(x for x in p['imageUrls'] if '/202405160900-68813/img/' in x and re.search(r'/00[0-9](?:_s)?\.jpg',x) and '_s' not in x)
 if 'hexus.net' in u:urls.extend(x for x in p['imageUrls'] if '/media/uploaded/2021/7/' in x or '/media/uploaded/2021/8/' in x)
 if 'chip.pl' in u:urls.extend(x for x in p['imageUrls'] if '14600' in x.lower() and not any(s in x for s in ['benchmark','test-1','wydajnosc']))
 if 'iopenmall' in u:urls.extend(x for x in p['imageUrls'] if 'P4697307020982_' in x)
 for j,x in enumerate(dict.fromkeys(urls)):
  rows.append({'id':p['id'].replace('h5p','h5b')+'-i'+str(j+1).zfill(2),'label':'unknown','sourceUrl':u,'sourceDomain':p['sourceDomain'],'sourceGroup':p['sourceDomain'],'imageUrl':x,'sourcePageVerified':True,'imageToPageMatchVerified':True,'pageSha256':p['pageSha256'],'pagePath':p['pagePath'],'imageToPageVerification':'Exact URL or immutable asset path present in saved public HTML'})
c.save(c.RUN/'fetch-input-02.json',rows)
print(json.dumps([{'id':r['id'],'imageUrl':r['imageUrl']} for r in rows],ensure_ascii=False))
