"""Public-page connectivity probe only; no recognition, no auth, no bypass."""
import sys, json, re, hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect7 as c
urls = [
 'https://jp.mercari.com/search?keyword=ryzen%20cpu',
 'https://www.olx.pl/elektronika/komputery/podzespoly-i-czesci/procesory/q-ryzen/',
 'https://www.willhaben.at/iad/kaufen-und-verkaufen/marktplatz/pc-komponenten/cpus-prozessoren-5880',
 'https://www.carousell.sg/categories/computers-tech-213/computer-parts-1064/'
]
def one(u):
 try:
  b, final, ct, status = c.get(u)
  d=c.RUN/'catalog-probes'; d.mkdir(exist_ok=True)
  p=d/(hashlib.sha256(u.encode()).hexdigest()[:16]+'.html')
  with p.open('xb') as f: f.write(b)
  t=c.normalize(b.decode('utf-8','replace'))
  return dict(url=u,status=status,length=len(b),path=str(p),mercariItems=list(dict.fromkeys(re.findall(r'/item/m[0-9]+',t)))[:6],olxItems=list(dict.fromkeys(re.findall(r'https://www.olx.pl/d/oferta/[^\s"<>]+',t)))[:3])
 except Exception as e: return dict(url=u,error=str(e))
with ThreadPoolExecutor(max_workers=4) as ex: out=list(ex.map(one,urls))
c.save(c.RUN/'catalog-probes-network.json',out); c.logblocked()
print(json.dumps(out,ensure_ascii=False),flush=True)
