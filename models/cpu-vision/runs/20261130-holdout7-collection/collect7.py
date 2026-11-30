"""Holdout5 collection only: public pages, original bytes, human review, fingerprints.
No OCR, classifier, Gemma or other recognition calls. All writes are exclusive.
"""
from pathlib import Path
from urllib.parse import urlsplit,urljoin,urlunsplit,parse_qsl,urlencode
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import argparse,hashlib,html,io,json,random,re,time,threading,urllib.request,urllib.error
import numpy as np
from PIL import Image,ImageOps,ImageDraw,ImageFont

RUN=Path(__file__).resolve().parent
REPO=RUN.parents[3]
H4=RUN.parent/'20261128-holdout4-collection'
BASE=Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
DEST=BASE/'cpu-holdout7'
EXT={'.jpg','.jpeg','.png','.webp','.avif','.bmp'}
def read(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,x):
 with Path(p).open('x',encoding='utf-8') as f:json.dump(x,f,ensure_ascii=False,indent=2)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def key(u):
 if not u:return None
 z=urlsplit(str(u));host=z.netloc.lower().removeprefix('www.')
 if re.search(r'(^|\.)ebay\.',host):
  m=re.search(r'/itm/(?:[^/]+/)?(\d+)',z.path)
  if m:return 'ebay/itm/'+m[1]
 if 'mercari.com' in host:
  m=re.search(r'/item/(m\d+)',z.path)
  if m:return 'mercari/'+m[1]
 q=[(a,b) for a,b in parse_qsl(z.query) if not a.startswith(('utm_','itm','_')) and a not in {'fbclid','gclid','spm','ref','hash','tracking','channelId','lv','srsltid'}]
 return urlunsplit(('',host,z.path.rstrip('/'),urlencode(sorted(q)),''))
def fp(p):
 with Image.open(p) as raw:
  im=ImageOps.exif_transpose(raw).convert('RGB')
  g=np.asarray(im.resize((9,8)).convert('L'));dh=sum(int(v)<<i for i,v in enumerate((g[:,1:]>g[:,:-1]).ravel()))
  return {'sha256':sha(p),'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),'dHash':f'{dh:016x}','size':list(im.size)},np.asarray(im.resize((24,24)),dtype=np.int16)

def prepare():
 labels=read(REPO/'models/cpu-vision/metadata.json')['labels'];rng=random.Random(2026112805)
 # Fixed before searching. Every label receives one image in each category;
 # 36 seeded labels receive one additional image per category: 150 + 150.
 extra=set(rng.sample(labels,36))
 quota=[{'label':l,'散片':2 if l in extra else 1,'盒裝':2 if l in extra else 1} for l in labels]
 save(RUN/'protocol.json',{'version':1,'seed':2026112805,'mainTarget':300,'mainBareTarget':150,'mainBoxedTarget':150,'challengeTarget':100,'challengeQuotas':{'notLegibleSupportedCpu':40,'unsupportedCpu':30,'nonCpu':30},'labelQuotas':quota,'labelMaximum':6,'unitMaximum':2,'minimumEnvironmentsTarget':15,'sourceMaximumFraction':0.10,'mainSourceCap':30,'challengeSourceCap':10,'capAlsoCheckedAgainstActualFinalCount':True,'sourceGrouping':'Conservative domain/store group unless independently documented physical photographic environments; all PayMore branches one source.','sampling':'Human-only eligibility first; seeded random priority within fixed label/category and challenge strata, with identity and source caps. No model outputs. Unfilled quotas remain deficits; no silent redistribution.','quality':'Unmodified original photographs, no render/illustration/overlay/watermark/mosaic; main labels complete incl suffix. Physical manufacturer markings are permitted. Challenge legibility is explicitly separate.','frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'recognitionExecuted':False})
 refs={r['path']:r for r in read(H4/'reference-fingerprints.json')}
 for p in (H4/'download-cache').glob('*'):
  if p.suffix.lower() in EXT:refs[str(p)]={'path':str(p),'scopes':['holdout4-all-downloads'],'label':None}
 for p in (BASE/'cpu-holdout4').rglob('*'):
  if p.is_file() and p.suffix.lower() in EXT:refs[str(p)]={'path':str(p),'scopes':['holdout4-all'],'label':p.relative_to(BASE/'cpu-holdout4').parts[0]}
 # Include all currently present source and formal photos, not only manifests.
 for base,scope in [(BASE/'cpu','cpu-all'),(Path('C:/Users/leo20/Desktop/cpu訓練'),'formal-and-pending')]:
  for p in base.rglob('*'):
   if p.is_file() and p.suffix.lower() in EXT:refs.setdefault(str(p),{'path':str(p),'scopes':[scope],'label':p.relative_to(base).parts[0]})
 rows=[];thumbs=[]
 def one(r):
  h,t=fp(r['path'])
  if r.get('sha256'):assert h['sha256']==r['sha256'],r['path']
  return {**r,**h},t
 with ThreadPoolExecutor(max_workers=4) as pool:
  for r,t in pool.map(one,refs.values()):rows.append(r);thumbs.append(t)
 save(RUN/'reference-fingerprints.json',rows)
 with (RUN/'reference-thumbs.npz').open('xb') as f:np.savez_compressed(f,thumbs=np.stack(thumbs))
 used=set(key(x) for x in read(H4/'used-source-keys.json'))
 def walk(x):
  if isinstance(x,dict):
   for k,v in x.items():
    if k in {'sourceUrl','sourceURL','finalSourceUrl','pageUrl','originalSourceUrl'} and isinstance(v,str) and v.startswith('http'):used.add(key(v))
    if isinstance(v,(dict,list)):walk(v)
  elif isinstance(x,list):
   for v in x:walk(v)
 for p in H4.glob('*.json'):
  try:walk(read(p))
  except (ValueError,UnicodeError):pass
 for base in [REPO/'reports',REPO/'models/cpu-vision/runs/20261127-blind-test',REPO/'models/cpu-vision/runs/20261127-holdout3-selection']:
  for p in base.rglob('*.json'):
   try:walk(read(p))
   except (ValueError,UnicodeError):pass
 save(RUN/'used-source-keys.json',sorted(x for x in used if x))
 save(RUN/'documentary-identities.json',read(H4/'documentary-identities.json'))
 protected=set(Path(r['path']) for r in rows)
 for base in [REPO/'models/cpu-vision',REPO/'scripts',REPO/'src',REPO/'public',REPO/'data/cpu-library',BASE/'cpu',BASE/'cpu-holdout4']:
  if base.exists():protected.update(p for p in base.rglob('*') if p.is_file() and not p.is_relative_to(RUN))
 for base in [DEST]:
  if base.exists():protected.update(p for p in base.rglob('*') if p.is_file())
 with ThreadPoolExecutor(max_workers=4) as pool:pmap=dict(zip(map(str,sorted(protected)),pool.map(sha,sorted(protected))))
 save(RUN/'protected-before.json',pmap)
 save(RUN/'baseline.json',{'referencePaths':len(rows),'referenceUniqueSha':len({r['sha256'] for r in rows}),'usedSources':len(used),'protectedFiles':len(pmap),'formalPlan':str(RUN.parent/'20261126-12100-fix/split-plan.json'),'formalPlanSha':sha(RUN.parent/'20261126-12100-fix/split-plan.json'),'recognitionExecuted':False})
 print(json.dumps(read(RUN/'baseline.json')),flush=True)

locks={};last={};guard=threading.Lock();blocked=set()
for b in RUN.glob('network-stop-*.json'):blocked.update(read(b)['hosts'])
def get(u,limit=25_000_000):
 assert urlsplit(u).scheme in {'http','https'}
 host=urlsplit(u).hostname
 with guard:lock=locks.setdefault(host,threading.Lock())
 with lock:
  assert host not in blocked,'Host stopped after login/challenge/access/rate-limit response'
  time.sleep(max(0,1.6-(time.monotonic()-last.get(host,0))))
  try:
   req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*'})
   with urllib.request.urlopen(req,timeout=22) as r:
    b=r.read(limit+1);assert len(b)<=limit
    if 'html' in r.headers.get('Content-Type',''):
     t=b[:500000].decode('utf-8','replace').lower()
     assert not any(x in t for x in ['cf-chl-platform','verify you are human','captcha-container','recaptcha-challenge','just a moment...']),'Verification challenge'
    assert not re.search(r'/(login|signin|auth)(/|\?|$)',urlsplit(r.url).path,re.I),'Login redirected'
    return b,r.url,r.headers.get('Content-Type',''),r.status
  except urllib.error.HTTPError as e:
   if e.code in {401,403,429}:blocked.add(host)
   raise
  except AssertionError as e:
   if 'challenge' in str(e).lower() or 'login' in str(e).lower():blocked.add(host)
   raise
  finally:last[host]=time.monotonic()
def logblocked():
 if blocked:save(RUN/('network-stop-'+str(time.time_ns())+'.json'),{'hosts':sorted(blocked),'bypassAttempted':False})
def normalize(t):
 t=html.unescape(t).replace('\\/','/')
 for a,b in [('\\u002F','/'),('\\u002f','/'),('\\u0026','&'),('\\u003A',':')]:t=t.replace(a,b)
 return t

def discover(inp,out):
 used=set(read(RUN/'used-source-keys.json'))
 def one(r):
  u=r['sourceUrl']
  if key(u) in used:return {**r,'status':'used-source'}
  try:
   b,final,ct,code=get(u);t=normalize(b.decode('utf-8','replace'))
   name='page-'+hashlib.sha256(u.encode()).hexdigest()[:16]+'.html';p=RUN/'pages'/name;p.parent.mkdir(exist_ok=True)
   if not p.exists():
    with p.open('xb') as f:f.write(b)
   urls=re.findall(r'https?://[^\s<>"\'\\]+',t)
   urls=[x for x in urls if re.search(r'\.(?:jpe?g|png|webp)(?:\?|$)',x,re.I)]
   urls += [urljoin(final,x) for x in re.findall(r'(?:src|href|data-src|data-full|data-original)=["\']([^"\']+\.(?:jpe?g|png|webp)(?:\?[^"\']*)?)["\']',t,re.I)]
   urls=list(dict.fromkeys(x for x in urls if not any(s in x.lower() for s in ['avatar','/logo','/icon','/author','/banner'])))
   if 'mercari.com' in u:
    m=re.search(r'/item/(m\d+)',u)
    if m:urls=[x for x in urls if m[1] in x and 'mercdn' in x]
   if 'ebay.' in u:urls=[x for x in urls if 'ebayimg.com/images/g/' in x]
   title=re.search(r'<title[^>]*>(.*?)</title>',t,re.S|re.I)
   return {**r,'status':'public-page','pagePath':str(p),'pageSha256':hashlib.sha256(b).hexdigest(),'finalSourceUrl':final,'sourceDomain':urlsplit(final).netloc.removeprefix('www.'),'pageTitle':title[1].strip() if title else None,'imageUrls':urls[:100],'sourcePageVerified':True,'httpStatus':code}
  except Exception as e:return {**r,'status':'unavailable','error':str(e)}
 with ThreadPoolExecutor(max_workers=4) as pool:res=list(pool.map(one,read(inp)))
 save(out,res);logblocked()
 print(json.dumps([{'id':r.get('id'),'label':r.get('label'),'status':r['status'],'images':len(r.get('imageUrls',[])),'error':r.get('error'),'first':r.get('imageUrls',[])[:2]} for r in res],ensure_ascii=False),flush=True)

def fetch(inp,out):
 refs=read(RUN/'reference-fingerprints.json');rt=np.load(RUN/'reference-thumbs.npz')['thumbs'];used=set(read(RUN/'used-source-keys.json'));cache=RUN/'download-cache';cache.mkdir(exist_ok=True)
 def one(r):
  try:
   assert key(r['sourceUrl']) not in used,'Used source'
   assert r.get('sourcePageVerified') and r.get('imageToPageMatchVerified'),'Public page/image association required'
   b,final,ct,code=get(r['imageUrl']);s=hashlib.sha256(b).hexdigest()
   with Image.open(io.BytesIO(b)) as raw:fmt=raw.format;size=list(raw.size);raw.verify()
   ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[fmt];assert min(size)>=250,'Small image'
   p=cache/(r['id']+'_'+s[:10]+ext)
   with p.open('xb') as f:f.write(b)
   h,t=fp(p);hits=[]
   for j,old in enumerate(refs):
    dist=(int(h['dHash'],16)^int(old['dHash'],16)).bit_count();mae=float(np.abs(t-rt[j]).mean()) if dist<=8 else None
    if s==old['sha256'] or h['pixelHash']==old['pixelHash'] or (dist<=8 and mae<18):hits.append({'path':old['path'],'label':old.get('label'),'sha256':old['sha256'],'dHashDistance':dist,'rgb24Mae':mae,'scopes':old['scopes']})
   return {**r,**h,'cachePath':str(p),'fetchStatus':'downloaded-original','finalImageUrl':final,'dedup':{'referencesCompared':len(refs),'matches':hits},'reencoded':False}
  except Exception as e:return {**r,'fetchStatus':'not-collected','error':str(e)}
 with ThreadPoolExecutor(max_workers=4) as pool:res=list(pool.map(one,read(inp)))
 save(out,res);logblocked()
 print(json.dumps([{'id':r['id'],'status':r['fetchStatus'],'size':r.get('size'),'hits':len(r.get('dedup',{}).get('matches',[])),'error':r.get('error')} for r in res],ensure_ascii=False),flush=True)
def sheets(inp,prefix):
 rows=[r for r in read(inp) if r.get('cachePath')];font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',18)
 for off in range(0,len(rows),12):
  im=Image.new('RGB',(1800,1800),'#ddd');d=ImageDraw.Draw(im)
  for k,r in enumerate(rows[off:off+12]):
   x=k%3*600;y=k//3*450
   with Image.open(r['cachePath']) as raw:z=ImageOps.exif_transpose(raw).convert('RGB');z.thumbnail((590,395));im.paste(z,(x+(600-z.width)//2,y+50+(395-z.height)//2))
   d.text((x+4,y+3),r['id']+' '+(r.get('label') or ''),font=font,fill='black');d.text((x+4,y+25),str(r['size'])+' hits='+str(len(r['dedup']['matches'])),font=font,fill='black')
  with Path(str(prefix)+f'-{off//12+1:02d}.jpg').open('xb') as f:im.save(f,format='JPEG',quality=95)
 print('sheets',len(rows),flush=True)
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('action',choices=['prepare','discover','fetch','sheets']);a.add_argument('input',nargs='?');a.add_argument('output',nargs='?');v=a.parse_args()
 if v.action=='prepare':prepare()
 else:{'discover':discover,'fetch':fetch,'sheets':sheets}[v.action](v.input,v.output)
