import collect7 as c
import sys,re,hashlib,json
rows=c.read(c.RUN/"detail-input-02.json");used=set(c.read(c.RUN/"used-source-keys.json"));groups=set(c.read(c.RUN/"used-source-groups.json"));out=[];exc=[]
for r in rows:
 u=r["sourceUrl"];lid=re.search(r"/inzerat/(\d+)/",u)[1];p=c.RUN/"pages"/("page-"+hashlib.sha256(u.encode()).hexdigest()[:16]+".html")
 if not p.exists():continue
 t=c.normalize(p.read_text("utf-8",errors="replace"));can=re.search(r'<link rel="canonical" href="([^"<>]+)',t)
 if not can or lid not in can[1]:exc.append({"id":r["id"],"reason":"listing-unavailable-or-redirected"});continue
 own=re.search(r"odeslatakci\('rating','(\d+)'",t);oh=hashlib.sha256(("bazos-public-rating-owner:"+(own[1]if own else "unknown")).encode()).hexdigest();sg="bazos.cz:public-owner:"+oh[:16]
 if c.key(u)in used or sg in groups:exc.append({"id":r["id"],"reason":"prior-listing-or-source-group"});continue
 urls=list(dict.fromkeys(re.findall(r'https://www\.bazos\.cz/img/\d+/\d+/'+lid+r'\.jpg(?:\?[^"<>\s]*)?',t)))
 title=re.search(r'<title>(.*?)</title>',t,re.S)
 for i,img in enumerate(urls[:3],1):out.append({**r,"id":r["id"]+"-i"+str(i).zfill(2),"imageUrl":img,"sourcePageVerified":True,"imageToPageMatchVerified":True,"sourceDomain":"bazos.cz","sourceGroup":sg,"publicOwnerHash":oh,"sourceGroupEvidence":"Hashed public rating-owner id in saved page; no contact action or author name retained.","listingKey":"bazos/"+lid,"pagePath":str(p),"pageSha256":c.sha(p),"pageTitle":title[1]if title else None})
c.save(c.RUN/sys.argv[1],out);c.save(c.RUN/(sys.argv[1]+"-excluded.json"),exc);print("images",len(out),"listings",len({x["listingKey"]for x in out}),flush=True)
