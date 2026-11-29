"""Human-read photographs only; random selection without recognition models."""
import collections,json,hashlib,re,random,secrets
from pathlib import Path
from urllib.parse import urlsplit,parse_qsl,urlencode,urlunsplit
from PIL import Image,ImageOps,ImageDraw,ImageFont
import collect as c
R=c.RUN

def canonical(u):
 s=urlsplit(u if '://' in u else 'https:'+u)
 host=s.netloc.lower().removeprefix('www.')
 q=[(k,v) for k,v in parse_qsl(s.query) if k not in {'srsltid','fbclid','gclid','s','ref','_pos','_sid','_ss'} and not k.startswith('utm_')]
 return c.key(urlunsplit((s.scheme,host,s.path,urlencode(q),'')))

def inputs():
 allrows={r['id']:r for p in sorted(R.glob('fetched-*.json')) for r in c.read(p) if r.get('fetchStatus')=='downloaded-original'}
 readings={}
 for p in sorted(R.glob('manual-readings-*.txt')):
  for line in p.read_text('utf-8-sig').splitlines():
   if not line or line.startswith('#'):continue
   a=line.split('|');assert len(a)==8,(p,line)
   rid,label,cat,sspec,fpo,serial,unit,note=a
   readings[rid]={'visualLabel':label,'category':cat,'reading':{'model':label,'sSpecOrOpn':sspec or None,'fpoOrBatch':fpo or None,'serial':serial or None},'unitOverride':unit or None,'note':note,'humanReadingRecord':str(p)}
 excluded={r['id']:r for p in R.glob('manual-rejected-*.json') for r in c.read(p)}
 excluded.update({
  'h4b03-025':{'reason':'sameFpoAsReference','reading':'V134J040','referenceSha256':'fede7af53e653c4dbe17f90dbc54e90be14aa4b41398a79f177423d288e8c183'},
  'h4b04-4-09':{'reason':'sameFpoAsReference','reading':'X250M427','referenceSha256':'dbc38082875dc846f8991a328c68d94461eab24d9b7e119d1432c3fff17cc378'},
  'h4b08-023':{'reason':'sameUnitBetterTwoViewsSelected','note':'保留 h4b09-p03-i01 和 i07，不選同單位第三視角'},
 })
 # Batch fingerprint threshold hits are quarantined, including cross-model hits.
 for pair in c.read(R/'mutual-dedup-01.json')['pairs']:
  excluded.setdefault(pair['a'],{'reason':'batchFingerprintThresholdMatch','match':pair,'note':'門檻命中保守排除，不宣稱一定同照片'})
 used={canonical(u) for u in c.read(R/'used-source-keys.json')}
 identities=c.read(R/'documentary-identities.json')
 qualified=[]
 for rid,r0 in allrows.items():
  r={**r0,**readings.get(rid,{})}
  if rid in excluded:continue
  if rid not in readings:continue
  if r['dedup']['matches']:
   excluded[rid]={'reason':'referenceFingerprintMatch','matches':r['dedup']['matches']};continue
  if canonical(r['sourceUrl']) in used:
   excluded[rid]={'reason':'previouslyUsedSourcePage'};continue
  reading=r['reading'];token=reading['serial'] if r['visualLabel'].startswith('R') else reading['fpoOrBatch']
  hits=[]
  if token:
   for sha,docs in identities.items():
    if token in json.dumps(docs,ensure_ascii=False):hits.append({'sha256':sha,'documents':docs})
  if hits:
   excluded[rid]={'reason':'documentaryIdentityMatch','token':token,'matches':hits};continue
  unit=r['unitOverride']
  if not unit:
   if token:unit=r['visualLabel']+':'+token
   else:unit='source-unit:'+hashlib.sha256(canonical(r['sourceUrl']).encode()).hexdigest()[:16]
  r['unitGroup']='holdout4:'+unit
  qualified.append(r)
 # Fill same-unit metadata from paired label photos, without pretending the field is visible in each image.
 for r in qualified:
  peers=[x for x in qualified if x['unitGroup']==r['unitGroup']]
  r['unitReading']={k:next((x['reading'][k] for x in peers if x['reading'].get(k)),None) for k in ['model','sSpecOrOpn','fpoOrBatch','serial']}
 return allrows,readings,excluded,qualified

def draft():
 allrows,readings,excluded,qualified=inputs()
 seed=secrets.randbits(64)
 c.save(R/'randomization-protocol.json',{'seed':seed,'method':'Human-readable eligibility and exclusions fixed first. Seeded random selection within model/category; max 4/model and 2/unit. No model outputs used.','candidateIds':sorted(r['id'] for r in qualified),'frozen':False})
 rng=random.Random(seed);chosen=[];counts=collections.Counter();units=collections.Counter()
 bylabel=collections.defaultdict(lambda:collections.defaultdict(list))
 for r in qualified:bylabel[r['visualLabel']][r['category']].append(r)
 for label,cats in sorted(bylabel.items()):
  for rows in cats.values():rng.shuffle(rows)
  catnames=list(cats);rng.shuffle(catnames)
  while any(cats.values()) and counts[label]<4:
   for cat in catnames:
    if not cats[cat] or counts[label]>=4:continue
    r=cats[cat].pop()
    if units[r['unitGroup']]>=2:continue
    chosen.append(r);units[r['unitGroup']]+=1;counts[label]+=1
 chosen.sort(key=lambda r:(r['visualLabel'],r['category'],r['id']))
 c.save(R/'qualified-pool.json',{'items':qualified,'exclusions':excluded})
 c.save(R/'draft-selection.json',{'items':chosen,'randomSeed':seed,'stats':{'images':len(chosen),'unitGroups':len(units),'byCategory':dict(collections.Counter(r['category'] for r in chosen)),'byLabel':dict(counts)}})
 print(json.dumps({'qualified':len(qualified),'readings':len(readings),'selected':len(chosen),'unitGroups':len(units),'byCategory':dict(collections.Counter(r['category'] for r in chosen)),'byLabel':dict(counts)},ensure_ascii=False))

def atlas():
 selected=c.read(R/'draft-selection.json')['items'];labels={r['visualLabel'] for r in selected}
 refs=c.read(R/'reference-fingerprints.json')
 # Include every reference scope and path for each selected label. Do not run OCR.
 rows=[r for r in refs if r['label'] in labels]
 rows.sort(key=lambda r:(r['label'],r['path']))
 font=ImageFont.truetype('C:/Windows/Fonts/arial.ttf',15)
 index=[]
 for page in range(0,len(rows),24):
  sheet=Image.new('RGB',(1800,6*350),'white');d=ImageDraw.Draw(sheet)
  for j,r in enumerate(rows[page:page+24]):
   num=page+j+1;x=(j%4)*450;y=(j//4)*350
   with Image.open(r['path']) as im:
    im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((445,305));sheet.paste(im,(x+(445-im.width)//2,y+35))
   d.text((x+3,y+2),f"{num:04d} {r['label']} {r['sha256'][:10]}",font=font,fill='black')
   d.text((x+3,y+18),Path(r['path']).name[:48],font=font,fill='black')
   index.append({'index':num,**r})
  out=R/f'reference-atlas-{page//24+1:02d}.jpg';sheet.save(out,quality=92)
 c.save(R/'reference-atlas-index.json',index)
 print(json.dumps({'references':len(rows),'pages':(len(rows)+23)//24,'labels':len(labels)}))

if __name__=='__main__':
 import sys
 {'draft':draft,'atlas':atlas}[sys.argv[1]]()
