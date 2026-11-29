"""Read-only image/provenance checks; no inference or model-result files."""
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import collections, hashlib, json, re
from PIL import Image, ImageOps, ImageDraw, ImageFont
import numpy as np

RUN=Path(__file__).resolve().parent
REPO=RUN.parents[3]
POOL=Path(r'C:/Users/leo20/Desktop/新增資料夾 (2)/cpu')
DATA=Path(r'C:/Users/leo20/Desktop/cpu訓練')
AUTO=REPO/'models/cpu-vision/runs/20261127-blind-test/candidates-auto.json'
BLIND=REPO/'models/cpu-vision/runs/20261127-blind-test/blind-set-frozen.json'
PLAN=REPO/'models/cpu-vision/runs/20261126-12100-fix/split-plan.json'
EXT={'.jpg','.jpeg','.png','.webp','.bmp','.avif','.gif'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(name,data):
 text=json.dumps(data,ensure_ascii=False,indent=2)
 (RUN/name).write_text(text,encoding='utf-8')
def moved(p):
 s=str(p).replace('\\','/')
 old='C:/Users/leo20/Desktop/新增資料夾 (2)/'
 if s.startswith(old) and not s.startswith(old+'cpu/'):s=s.replace(old,old+'cpu/',1)
 return Path(s)
def urlkey(url):
 if not url:return None
 u=urlsplit(url);host=u.netloc.lower().removeprefix('www.')
 if host=='ebay.com':
  m=re.search(r'/itm/(?:[^/]+/)?(\d+)',u.path)
  if m:return 'ebay.com/itm/'+m[1]
 q=[(k,v) for k,v in parse_qsl(u.query) if not k.startswith(('utm_','itm','_')) and k not in {'fbclid','gclid','spm','ref','hash','tracking','channelId','lv'}]
 return urlunsplit(('',host,u.path.rstrip('/'),urlencode(sorted(q)),''))
def fp(p):
 with Image.open(p) as im:
  im=ImageOps.exif_transpose(im).convert('RGB')
  px=hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest()
  g=np.asarray(im.resize((9,8)).convert('L'))
  h=sum(int(v)<<i for i,v in enumerate((g[:,1:]>g[:,:-1]).ravel()))
  return {'pixelHash':px,'dHash':f'{h:016x}','size':list(im.size)},np.asarray(im.resize((24,24)),dtype=np.int16)
def walk(x,source=None):
 if isinstance(x,dict):
  source=x.get('sourceUrl') or x.get('pageUrl') or x.get('sourcePage') or x.get('page') or source
  if not isinstance(source,str) or not source.startswith(('https://','http://')):source=None
  yield x,source
  for v in x.values():yield from walk(v,source)
 elif isinstance(x,list):
  for v in x:yield from walk(v,source)

auto=read(AUTO);blind=read(BLIND)['items'];formal=read(PLAN)['rows']
assert (len(auto),len(blind),len(formal))==(444,194,1637)
source_index=collections.defaultdict(set);meta_index=collections.defaultdict(list);parents=collections.defaultdict(list)
metadata=[]
for p in (REPO/'reports').rglob('*.json'):
 n=p.name
 if any(t in n for t in ['backup','before','fingerprint','protected','ocr','model','prediction','result']):continue
 if p.stat().st_size>5_000_000:continue
 if any(t in n for t in ['batch','review','source','crop','approved','admission','eligibility']):metadata.append(p)
for p in (REPO/'models/cpu-vision/runs').glob('*/*.json'):
 if p.name in {'manifest-topup.json','source-manifest.json','manifest-new67.json','manifest-topup8-claude.json','manifest-batch2-claude.json','external-parents.json'}:metadata.append(p)
metadata += [p for p in DATA.glob('*.json') if '圖片來源' in p.name or '整理清單' in p.name]
metadata += [AUTO,PLAN,BLIND]
for p in metadata:
 try:d=read(p)
 except (ValueError,OSError):continue
 for row,url in walk(d):
  s=row.get('sha256')
  if isinstance(s,str) and re.fullmatch('[0-9a-f]{64}',s):
   if url:source_index[s].add(url)
   # Keep documentary identities, not old OCR or prediction fields.
   if row.get('reading') or row.get('entityGroup'):
    meta_index[s].append({k:row[k] for k in ['reading','entityGroup'] if k in row})
   parent=row.get('parentSha256')
   if isinstance(parent,str) and len(parent)==64:parents[s].append(parent)
formalsha={r['sha256'] for r in formal};blindsha={r['sha256'] for r in blind}
parent_formal=set()
for s in formalsha:
 parent_formal.update(parents[s])
for p in (REPO/'models/cpu-vision/runs').glob('*/external-parents.json'):
 for row,_ in walk(read(p)):
  if row.get('sha256'):parent_formal.add(row['sha256'])
formalsources={urlkey(u) for s in formalsha for u in source_index[s]}
blindsources={urlkey(u) for s in blindsha for u in source_index[s]}
auto_map={r['sha256']:r for r in auto}
for row in auto+blind:
 p=moved(row['path'])
 assert p.is_relative_to(POOL) and p.exists(),str(p)
 assert sha(p)==row['sha256'],str(p)
references=[];refthumb=[]
for kind,rows in [('formal',formal),('blind',blind)]:
 for row in rows:
  p=Path(row['path']) if kind=='formal' else moved(row['path'])
  assert sha(p)==row['sha256'],str(p)
  f,t=fp(p)
  references.append({'kind':kind,'path':str(p),'sha256':row['sha256'],'label':row.get('label'),**f})
  refthumb.append(t)
print('references',len(references),flush=True)
bysha=collections.defaultdict(list);bypixel=collections.defaultdict(list)
for r in references:bysha[r['sha256']].append(r);bypixel[r['pixelHash']].append(r)
refhash=[int(r['dHash'],16) for r in references]
inventory=[];queue=[];rejected=[];poolthumb={}
for i,p in enumerate(sorted(p for p in POOL.rglob('*') if p.is_file() and p.suffix.lower() in EXT),1):
 s=sha(p);rel=p.relative_to(POOL);f,t=fp(p)
 urls=sorted(source_index[s]);primary=auto_map.get(s,{}).get('sourceUrl') or (urls[0] if urls else None)
 row={'id':i,'path':str(p),'sha256':s,'folderLabel':rel.parts[0],
      'category':'盒裝' if '盒裝' in rel.parts else '散片',
      'sourceUrl':primary,'sourceUrls':urls,'inAutoPool':s in auto_map,**f}
 sameformal=sorted({u for u in urls if urlkey(u) in formalsources})
 sameblind=sorted({u for u in urls if urlkey(u) in blindsources})
 row['sourceRelation']='sameSourceAsFormal' if sameformal else 'newSource'
 row['sameSourceFormalUrls']=sameformal
 reasons=[];matches=[]
 if s in formalsha:reasons.append('formal_sha256')
 if s in blindsha:reasons.append('blind_sha256')
 if s in parent_formal:reasons.append('parent_of_formal_crop')
 if sameblind:reasons.append('same_source_as_blind');row['sameSourceBlindUrls']=sameblind
 if not reasons:
  exact=bypixel.get(f['pixelHash'],[])
  if exact:reasons.append('normalized_pixels_duplicate');matches+=exact
  else:
   h=int(f['dHash'],16)
   for j,rh in enumerate(refhash):
    distance=(h^rh).bit_count()
    if distance<=8:
     mae=float(np.abs(t-refthumb[j]).mean())
     if mae<18:matches.append({**references[j],'distance':distance,'mae':round(mae,5)})
   if matches:reasons.append('near_duplicate_formal_or_blind')
 if matches:row['referenceMatches']=matches
 inventory.append(row)
 if reasons:rejected.append({**row,'reasons':reasons,'reviewType':'deterministic_exclusion'})
 else:queue.append(row);poolthumb[i]=t
save('input-inventory.json',inventory)
save('deterministic-rejected.json',rejected)
save('manual-queue.json',queue)
save('reference-index.json',references)
save('provenance-index.json',{'sources':{k:sorted(v) for k,v in source_index.items()},'documentaryIdentities':dict(meta_index),
 'formalCropParents':sorted(parent_formal),'metadataFiles':[str(p) for p in metadata]})
save('input-checks.json',{'modelInferenceExecuted':False,'modelResultsRead':False,'sourceRoot':str(POOL),
 'inputs':{str(p):sha(p) for p in [AUTO,BLIND,PLAN]},'counts':{'sourceImages':len(inventory),'auto':444,'blind':194,'formal':1637,'deterministicRejected':len(rejected),'manualQueue':len(queue)},
 'dedupRule':'SHA256 or EXIF RGB pixel hash or dHash<=8 AND 24x24 RGB MAE<18',
 'allSourceHashes':{r['path']:r['sha256'] for r in inventory}})
font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',18)
(RUN/'contact').mkdir(exist_ok=True)
for page in range(0,len(queue),12):
 sheet=Image.new('RGB',(1800,1800),'#dddddd');draw=ImageDraw.Draw(sheet)
 for k,row in enumerate(queue[page:page+12]):
  x=(k%3)*600;y=(k//3)*450
  with Image.open(row['path']) as im:
   im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((590,405))
   sheet.paste(im,(x+(600-im.width)//2,y+30+(410-im.height)//2))
  draw.text((x+7,y+5),f"{row['id']:03d} {row['folderLabel']} {row['size'][0]}x{row['size'][1]}",font=font,fill='black')
 sheet.save(RUN/'contact'/f'page-{page//12+1:02d}.jpg',quality=92)
print(json.dumps({'queue':len(queue),'rejected':len(rejected),'reasonCounts':dict(collections.Counter(z for r in rejected for z in r['reasons'])),'unknownSource':sum(not r['sourceUrl'] for r in queue)},ensure_ascii=True))
