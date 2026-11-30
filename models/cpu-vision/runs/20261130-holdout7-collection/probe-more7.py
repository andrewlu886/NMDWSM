import hashlib,json,re
from concurrent.futures import ThreadPoolExecutor
import collect7 as c
urls=[
'https://pc.bazos.cz/procesory/',
'https://aukro.cz/intel-core-i5-12400f-lga-1700-s-chladicem-7142860522',
'https://www.subito.it/annunci-italia/vendita/informatica/?q=processore+i7',
'https://www.ricardo.ch/de/a/amd-ryzen-7700-1306031582/',
'https://jp.mercari.com/item/m37208494670',
'https://www.willhaben.at/iad/kaufen-und-verkaufen/d/amd-ryzen-9-7950x-2130512740/'
]
def one(u):
 try:
  b,final,ct,status=c.get(u);p=c.RUN/'catalog-probes'/('more-'+hashlib.sha256(u.encode()).hexdigest()[:16]+'.html')
  with p.open('xb')as f:f.write(b)
  t=c.normalize(b.decode('utf-8','replace'))
  return dict(url=u,final=final,status=status,length=len(b),path=str(p),title=re.findall(r'<title[^>]*>(.*?)</title>',t,re.S)[:1],images=list(dict.fromkeys(re.findall(r'https?://[^\s<>"\x27\\]+\.(?:jpg|jpeg|png|webp)(?:\?[^\s<>"\x27\\]*)?',t,re.I)))[:8])
 except Exception as e:return dict(url=u,error=str(e))
with ThreadPoolExecutor(max_workers=4)as ex:out=list(ex.map(one,urls))
c.save(c.RUN/'catalog-probes-more.json',out);c.logblocked();print(json.dumps(out,ensure_ascii=False),flush=True)
