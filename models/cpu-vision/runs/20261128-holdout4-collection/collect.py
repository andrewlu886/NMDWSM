"""Holdout4: public original photographs and documentary/fingerprint checks only.
All output uses exclusive create. No recognition/OCR/model imports or calls.
"""
from pathlib import Path
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode,urljoin
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import argparse,hashlib,html,io,json,re,urllib.request
import numpy as np
from PIL import Image,ImageOps,ImageDraw,ImageFont

RUN=Path(__file__).resolve().parent;REPO=RUN.parents[3]
OLD=Path(r'C:/Users/leo20/Desktop/新增資料夾 (2)/cpu')
DEST=OLD.parent/'cpu-holdout4'
EXT={'.jpg','.jpeg','.png','.webp','.bmp','.avif','.gif'}
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,d):
 with Path(p).open('x',encoding='utf-8') as f:json.dump(d,f,ensure_ascii=False,indent=2)
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def moved(p):
 s=str(p).replace('\\','/');base='C:/Users/leo20/Desktop/新增資料夾 (2)/'
 if s.startswith(base) and not s.startswith(base+'cpu/'):s=s.replace(base,base+'cpu/',1)
 return str(Path(s))
def key(u):
 if not u:return None
 z=urlsplit(u);host=z.netloc.lower().removeprefix('www.')
 if host=='ebay.com':
  m=re.search(r'/itm/(?:[^/]+/)?(\d+)',z.path)
  if m:return 'ebay.com/itm/'+m[1]
 q=[(k,v) for k,v in parse_qsl(z.query) if not k.startswith(('utm_','itm','_')) and k not in {'fbclid','gclid','spm','ref','hash','tracking','channelId','lv'}]
 return urlunsplit(('',host,z.path.rstrip('/'),urlencode(sorted(q)),''))
def fp(p):
 with Image.open(p) as raw:
  im=ImageOps.exif_transpose(raw).convert('RGB')
  g=np.asarray(im.resize((9,8)).convert('L'));dh=sum(int(v)<<i for i,v in enumerate((g[:,1:]>g[:,:-1]).ravel()))
  return {'sha256':sha(p),'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),'dHash':f'{dh:016x}','size':list(im.size)},np.asarray(im.resize((24,24)),dtype=np.int16)
def prepare():
 manifests=[REPO/'models/cpu-vision/runs/20261126-12100-fix/split-plan.json',REPO/'models/cpu-vision/runs/20261127-blind-test/blind-set-frozen.json',REPO/'models/cpu-vision/runs/20261127-blind-test/candidates-auto.json',REPO/'models/cpu-vision/runs/20261127-holdout3-selection/selection.json']
 form=read(manifests[0])['rows'];blind=read(manifests[1])['items'];auto=read(manifests[2]);h3=read(manifests[3])['items']
 references={}
 for scope,rows in [('formal',form),('blind',blind),('auto',auto),('holdout3',h3)]:
  for r in rows:
   p=r['path'] if scope=='formal' else moved(r['path']);assert sha(p)==r['sha256']
   rec=references.setdefault(p,{'path':p,'sha256':r['sha256'],'label':r.get('label') or r.get('folderLabel') or r.get('visualLabel'),'scopes':[]})
   rec['scopes'].append(scope)
 for p in OLD.rglob('*'):
  if p.is_file() and p.suffix.lower() in EXT:
   z=references.setdefault(str(p),{'path':str(p),'sha256':sha(p),'label':p.relative_to(OLD).parts[0],'scopes':[]});z['scopes'].append('cpu-all')
 refs=[];thumbs=[]
 def one(r):
  h,t=fp(r['path']);assert h['sha256']==r['sha256'];return {**r,**h},t
 with ThreadPoolExecutor(max_workers=4) as pool:
  for r,t in pool.map(one,references.values()):refs.append(r);thumbs.append(t)
 save(RUN/'reference-fingerprints.json',refs)
 with (RUN/'reference-thumbs.npz').open('xb') as f:np.savez_compressed(f,thumbs=np.stack(thumbs))
 p3=REPO/'models/cpu-vision/runs/20261127-holdout3-selection'
 prov=read(p3/'provenance-recovered.json');oldprov=read(p3/'provenance-index.json')
 used={key(u) for us in prov['sources'].values() for u in us}
 sourcefiles=[]
 for p in OLD.rglob('*.txt'):
  if any(w in p.name for w in ['來源','查詢']):
   text=p.read_text('utf-8-sig',errors='replace');used.update(key(html.unescape(u).rstrip(').,]')) for u in re.findall(r'https?://[^\s<>"\']+',text));sourcefiles.append(p)
 used.update(key(r.get('sourceUrl')) for r in auto+blind+h3 if r.get('sourceUrl'))
 save(RUN/'used-source-keys.json',sorted(u for u in used if u))
 save(RUN/'documentary-identities.json',oldprov['documentaryIdentities'])
 paths=set(Path(r['path']) for r in refs)|set(manifests)|set(sourcefiles)
 # Protect existing runs, live models, source collection and website without opening model outputs.
 for base in [REPO/'models/cpu-vision',REPO/'public',REPO/'src',REPO/'data/cpu-library',OLD]:
  if base.exists():paths.update(p for p in base.rglob('*') if p.is_file() and not p.is_relative_to(RUN))
 with ThreadPoolExecutor(max_workers=4) as pool:protected=dict(zip(map(str,sorted(paths)),pool.map(sha,sorted(paths))))
 save(RUN/'protected-before.json',protected)
 save(RUN/'baseline.json',{'referencePaths':len(refs),'formalRows':len(form),'blindRows':len(blind),'autoRows':len(auto),'holdout3Rows':len(h3),'oldCpuImages':sum('cpu-all' in r['scopes'] for r in refs),'usedSourceKeys':len(used),'labels':read(REPO/'models/cpu-vision/metadata.json')['labels'],'inputs':{str(p):sha(p) for p in manifests},'protectedFiles':len(protected),'modelInferenceExecuted':False})
 print(json.dumps(read(RUN/'baseline.json'),ensure_ascii=False),flush=True)

def get(u,limit=20_000_000):
 assert urlsplit(u).scheme in ('http','https')
 req=urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*'})
 with urllib.request.urlopen(req,timeout=25) as r:
  b=r.read(limit+1);assert len(b)<=limit
  return b,r.url,r.headers.get('Content-Type',''),r.status
def discover(inp,out):
 used=set(read(RUN/'used-source-keys.json'))
 def one(r):
  r=dict(r)
  if key(r['sourceUrl']) in used:return {**r,'status':'excluded-used-source'}
  try:
   b,u,ct,code=get(r['sourceUrl']);t=html.unescape(b.decode('utf-8','replace')).replace('\\/','/')
   for a,z in [('\\u002F','/'),('\\u002f','/'),('\\u003A',':'),('\\u0026','&')]:t=t.replace(a,z)
   assert not any(s in t[:400000].lower() for s in ['cf-chl-platform','verify you are human','just a moment...','verify/traffic/','captcha-container','recaptcha-challenge']), 'Login/verification challenge; no bypass'
   assert not re.search(r'/(login|signin|auth)(/|\?|$)',urlsplit(u).path,re.I),'Redirected to login'
   urls=re.findall(r'https?://[^\s<>"\'\\]+',t)
   urls=[z for z in urls if re.search(r'\.(jpe?g|png|webp)(\?|$)',z,re.I)]
   urls += [urljoin(u,z) for z in re.findall(r'(?:src|href|data-src)=["\']([^"\']+\.(?:jpe?g|png|webp)(?:\?[^"\']*)?)["\']',t,re.I)]
   item=re.search(r'/item/(m\d+)',r['sourceUrl'])
   if item:urls=[z for z in urls if item[1] in z and 'mercdn' in z]
   if 'paypayfleamarket.yahoo.co.jp/item/' in r['sourceUrl']:urls=[z for z in urls if z.startswith('https://auctions.c.yimg.jp/')]
   urls=list(dict.fromkeys(z.replace('&amp;','&') for z in urls if not any(w in z.lower() for w in ['/profiles/','avatar','author','logo.','icon.'])))
   return {**r,'status':'public-page','httpStatus':code,'finalUrl':u,'pageSha256':hashlib.sha256(b).hexdigest(),'imageUrls':urls[:100],'sourcePageVerified':True,'noLoginOrChallengeBypass':True}
  except Exception as e:return {**r,'status':'unavailable','error':str(e)}
 with ThreadPoolExecutor(max_workers=3) as pool:res=list(pool.map(one,read(inp)))
 save(out,res);print(json.dumps([{'sourceUrl':r['sourceUrl'],'model':r.get('model'),'status':r['status'],'images':len(r.get('imageUrls',[])),'error':r.get('error'),'firstImages':r.get('imageUrls',[])[:2]} for r in res],ensure_ascii=False),flush=True)
def fetch(inp,out):
 refs=read(RUN/'reference-fingerprints.json');rt=np.load(RUN/'reference-thumbs.npz')['thumbs'];used=set(read(RUN/'used-source-keys.json'))
 cache=RUN/'download-cache';cache.mkdir(exist_ok=True)
 res=[]
 for r in read(inp):
  r=dict(r)
  try:
   assert key(r['sourceUrl']) not in used,'Used source'
   assert r.get('sourcePageVerified') and r.get('imageToPageMatchVerified'),'Public page/image association required'
   b,u,ct,code=get(r['imageUrl']);s=hashlib.sha256(b).hexdigest()
   with Image.open(io.BytesIO(b)) as im:fmt=im.format;size=im.size;im.verify()
   ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[fmt];assert min(size)>=250,'Too small'
   p=cache/(r['id']+'_'+s[:10]+ext)
   with p.open('xb') as f:f.write(b)
   h,t=fp(p);matches=[]
   for j,old in enumerate(refs):
    dist=(int(h['dHash'],16)^int(old['dHash'],16)).bit_count();mae=float(np.abs(t-rt[j]).mean()) if dist<=8 else None
    if s==old['sha256'] or h['pixelHash']==old['pixelHash'] or (dist<=8 and mae<18):matches.append({'path':old['path'],'sha256':old['sha256'],'label':old['label'],'scopes':old['scopes'],'dHashDistance':dist,'rgb24Mae':mae})
   r.update({'cachePath':str(p),'sha256':s,'pixelHash':h['pixelHash'],'dHash':h['dHash'],'size':list(size),'reencoded':False,'imageResponseStatus':code,'finalImageUrl':u,'fetchStatus':'downloaded-original','dedup':{'referencesCompared':len(refs),'matches':matches}})
  except Exception as e:r.update({'fetchStatus':'not-collected','error':str(e)})
  res.append(r)
 save(out,res);print(json.dumps([{k:r.get(k) for k in ('id','model','fetchStatus','sha256','size','error')}|{'matches':len(r.get('dedup',{}).get('matches',[]))} for r in res],ensure_ascii=False),flush=True)
def sheets(inp,prefix):
 rows=[r for r in read(inp) if r.get('cachePath')];font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',17)
 for off in range(0,len(rows),12):
  im=Image.new('RGB',(1800,1800),'#dddddd');d=ImageDraw.Draw(im)
  for k,r in enumerate(rows[off:off+12]):
   x=k%3*600;y=k//3*450
   with Image.open(r['cachePath']) as raw:
    z=ImageOps.exif_transpose(raw).convert('RGB');z.thumbnail((590,400));im.paste(z,(x+(600-z.width)//2,y+42+(400-z.height)//2))
   d.text((x+4,y+4),r['id']+' '+r.get('model','')+' '+str(r['size']),font=font,fill='black')
   d.text((x+4,y+24),'matches='+str(len(r['dedup']['matches'])),font=font,fill='black')
  p=Path(str(prefix)+f'-{off//12+1:02d}.jpg')
  with p.open('xb') as f:im.save(f,format='JPEG',quality=94)
 print('sheets',len(rows))
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('action',choices=['prepare','discover','fetch','sheets']);a.add_argument('input',nargs='?');a.add_argument('output',nargs='?');z=a.parse_args()
 if z.action=='prepare':prepare()
 else:{'discover':discover,'fetch':fetch,'sheets':sheets}[z.action](z.input,z.output)
