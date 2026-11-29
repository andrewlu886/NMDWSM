"""Local documentary source recovery and visual reference sheets. No inference."""
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from collections import defaultdict, Counter
import hashlib, json, re
from PIL import Image, ImageOps, ImageDraw, ImageFont

RUN=Path(__file__).resolve().parent
REPO=RUN.parents[3]
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(n,d): (RUN/n).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def key(url):
 if not url:return None
 u=urlsplit(url);host=u.netloc.lower().removeprefix('www.')
 if host=='ebay.com':
  m=re.search(r'/itm/(?:[^/]+/)?(\d+)',u.path)
  if m:return 'ebay.com/itm/'+m[1]
 q=[(k,v) for k,v in parse_qsl(u.query) if not k.startswith(('utm_','itm','_')) and k not in {'fbclid','gclid','spm','ref','hash','tracking','channelId','lv'}]
 return urlunsplit(('',host,u.path.rstrip('/'),urlencode(sorted(q)),''))
def walk(x,source=None):
 if isinstance(x,dict):
  source=x.get('sourceUrl') or x.get('pageUrl') or x.get('sourcePage') or x.get('postUrl') or x.get('page') or source
  if not isinstance(source,str) or not source.startswith(('http://','https://')):source=None
  yield x,source
  for v in x.values():yield from walk(v,source)
 elif isinstance(x,list):
  for v in x:yield from walk(v,source)

prov=read(RUN/'provenance-index.json')
sources=defaultdict(set,{s:set(u) for s,u in prov['sources'].items()})
extra=list((REPO/'reports/cpu-web-boxed-round2-20261125').glob('fetch*.json'))
extra+=list((REPO/'reports/cpu-web-collection-20261125').glob('fetch*.json'))
extra+=[REPO/'reports/cpu-user-r5-5500gt-review-20261123/review-request.json']
for p in extra:
 for row,url in walk(read(p)):
  s=row.get('sha256')
  if isinstance(s,str) and re.fullmatch('[0-9a-f]{64}',s):
   if url:sources[s].add(url)
   for u in row.get('sourceUrls',[]):
    if isinstance(u,str) and u.startswith(('http://','https://')):sources[s].add(u)
formal=read(REPO/'models/cpu-vision/runs/20261126-12100-fix/split-plan.json')['rows']
blind=read(REPO/'models/cpu-vision/runs/20261127-blind-test/blind-set-frozen.json')['items']
formalkeys=defaultdict(list);blindkeys=defaultdict(list)
for dest,rows in [(formalkeys,formal),(blindkeys,blind)]:
 for r in rows:
  for u in sources[r['sha256']]:dest[key(u)].append({k:r[k] for k in ('path','sha256','label') if k in r})
inv=read(RUN/'input-inventory.json')
for r in inv:
 urls=sorted(sources[r['sha256']]);r['sourceUrls']=urls
 if not r.get('sourceUrl') and urls:r['sourceUrl']=urls[0]
 r['formalSourceMatches']=[{'sourceKey':key(u),'references':formalkeys[key(u)]} for u in urls if key(u) in formalkeys]
 r['blindSourceMatches']=[{'sourceKey':key(u),'references':blindkeys[key(u)]} for u in urls if key(u) in blindkeys]
 r['sourceRelation']='sameSourceAsFormal' if r['formalSourceMatches'] else ('newSource' if urls else None)
save('provenance-recovered.json',{'sources':{s:sorted(v) for s,v in sources.items()},'additionalMetadata':{str(p):sha(p) for p in extra},'formalSourceCoverage':sum(bool(sources[r['sha256']]) for r in formal),'blindSourceCoverage':sum(bool(sources[r['sha256']]) for r in blind)})
save('inventory-with-sources.json',inv)

labels=['i5-12600','i5-14600K','i9-12900K','i9-13900K','i9-13900KS','R5-5500GT','R5-8400F','R7-5700X','Ultra 5 250K Plus']
refs=[]
for r in formal:
 if r['label'] in labels:refs.append({'refId':len(refs)+1,'kind':'formal',**r})
for r in blind:
 if r.get('folderLabel',r.get('label')) in labels:
  r=dict(r);s=r['path'].replace('\\','/');base='C:/Users/leo20/Desktop/新增資料夾 (2)/'
  if not s.startswith(base+'cpu/'):s=s.replace(base,base+'cpu/',1)
  r['path']=s;refs.append({'refId':len(refs)+1,'kind':'blind',**r})
save('visual-reference-map.json',refs)
font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',17)
(RUN/'reference-contact').mkdir(exist_ok=True)
for page in range(0,len(refs),12):
 sheet=Image.new('RGB',(1800,1800),'#dddddd');draw=ImageDraw.Draw(sheet)
 for k,r in enumerate(refs[page:page+12]):
  x=k%3*600;y=k//3*450
  with Image.open(r['path']) as im:
   im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((590,395));sheet.paste(im,(x+(600-im.width)//2,y+48+(395-im.height)//2))
  name=Path(r['path']).name
  draw.text((x+5,y+3),f"REF{r['refId']} {r['kind']} {r.get('label',r.get('folderLabel'))}",font=font,fill='black')
  draw.text((x+5,y+25),name[:58],font=font,fill='black')
 sheet.save(RUN/'reference-contact'/f'ref-{page//12+1:02d}.jpg',quality=93)
print(json.dumps({'references':len(refs),'sourceCoverage':{'formal':sum(bool(sources[r['sha256']]) for r in formal),'blind':sum(bool(sources[r['sha256']]) for r in blind)},'candidates':[{k:r[k] for k in ('id','sourceUrl','sourceRelation')} for r in inv if r['id'] in [12,51,94,171,209,220,222,345,405,457,570]]},ensure_ascii=False))
