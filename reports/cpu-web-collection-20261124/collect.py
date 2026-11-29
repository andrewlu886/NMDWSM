"""Collect user-authorized public originals into the separate pending archive only."""
import argparse
import concurrent.futures
import hashlib
import io
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from html.parser import HTMLParser
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
DEST = Path('C:/Users/leo20/Desktop/\u65b0\u589e\u8cc7\u6599\u593e (2)')
PLAN = ROOT / 'models/cpu-vision/runs/20261124-u9285-topup/split-plan.json'
UA = 'CodexCPUPhotoReview/1.0'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def save_new(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def fp(p):
    with Image.open(p) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        gray = np.asarray(im.resize((9, 8)).convert('L'))
        dh = sum(int(b) << i for i, b in enumerate((gray[:, 1:] > gray[:, :-1]).flatten()))
        return {'path':str(p), 'sha256':sha(p),
                'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
                'dhash':str(dh), 'dhashHex':format(dh,'016x'),
                'width':im.width,'height':im.height}, np.asarray(im.resize((24,24)),dtype=np.uint8)


def prepare():
    plan = read(PLAN)
    assert len(plan['rows']) == 1531
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        refs = list(pool.map(lambda r:fp(Path(r['path'])), plan['rows']))
    for r,(h,_) in zip(plan['rows'],refs):
        assert r['sha256'] == h['sha256'], r['path']
    save_new(OUT/'formal-fingerprints.json',[h for h,_ in refs])
    with (OUT/'formal-thumbs.npz').open('xb') as f:
        np.savez_compressed(f,thumbs=np.stack([t for _,t in refs]))
    ocr = read(ROOT/'models/cpu-vision/runs/20261122-train-v4/ocr.json')
    identities=[]
    for r in plan['rows']:
        text=' '.join(str(t[0]) for t in ocr.get(r['sha256'],[]) if isinstance(t,list) and t)
        identities.append({'path':r['path'],'model':r['label'],'sha256':r['sha256'],
                           'entityGroup':r.get('entityGroup'),'jointGroup':r.get('jointGroup'),
                           'ocrText':text,'split':r.get('split')})
    save_new(OUT/'formal-identity-index.json',identities)
    # Snapshot current bytes, not historical hashes affected by earlier user moves.
    protected=set(Path(p) for p in read(PLAN.parent/'protected-before.json') if Path(p).is_file())
    protected.update(p for p in PLAN.parent.rglob('*') if p.is_file())
    protected.update(Path(r['path']) for r in plan['rows'])
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        hashes=list(pool.map(sha,sorted(protected)))
    save_new(OUT/'protected-before.json',dict(zip(map(str,sorted(protected)),hashes)))
    save_new(OUT/'baseline.json',{'plan':str(PLAN),'sha256':sha(PLAN),'rows':1531,'protectedFiles':len(protected),'utc':datetime.now(timezone.utc).isoformat()})
    print(json.dumps({'preparedReferences':len(refs),'protectedFiles':len(protected)}))


def get(url, limit=30000000):
    req=urllib.request.Request(url,headers={'User-Agent':UA})
    with urllib.request.urlopen(req,timeout=20) as r:
        if r.url.lower().startswith(('https://www.facebook.','https://facebook.','https://m.facebook.')):
            raise RuntimeError('Forbidden redirect to Facebook')
        data=r.read(limit+1)
        if len(data)>limit: raise RuntimeError('response exceeds size limit')
        return data,r.url,r.headers.get('Content-Type','')


def robots(url, cache):
    u=urllib.parse.urlsplit(url)
    if any(t in u.hostname.lower() for t in ['facebook','ebay','ebayimg']):
        return {'allowed':False,'reason':'User excludes Facebook; eBay robots preamble prohibits non-search-engine automated access.'}
    origin=u.scheme+'://'+u.netloc
    if origin not in cache:
        roboturl=origin+'/robots.txt'
        try:
            data,_,_=get(roboturl,1000000)
            text=data.decode('utf-8','replace')
            rp=urllib.robotparser.RobotFileParser();rp.parse(text.splitlines())
            # Honor explicit prohibitions in preambles as well as path directives.
            prohibited=bool(re.search(r'automated.{0,45}(strictly prohibited|not permitted|forbidden)',text,re.I))
            cache[origin]={'parser':rp,'status':200,'prohibited':prohibited,'robotsSha256':hashlib.sha256(data).hexdigest()}
        except urllib.error.HTTPError as e:
            cache[origin]={'status':e.code,'allowed':e.code in (404,410)}
        except Exception as e:
            cache[origin]={'status':'unavailable','allowed':False,'error':str(e)}
    r=cache[origin]
    allow=(not r.get('prohibited',False) and r['parser'].can_fetch(UA,url)) if 'parser' in r else r['allowed']
    return {'allowed':allow,'origin':origin,'robotsStatus':r['status'],'robotsSha256':r.get('robotsSha256'),'error':r.get('error')}


def fetch(inputfile):
    items=read(inputfile)
    cache={}
    logs=[]
    for item in items:
        row=dict(item)
        try:
            checks=[robots(row[k],cache) for k in ('sourceUrl','imageUrl')]
            row['accessChecks']=checks
            if not all(x['allowed'] for x in checks): raise RuntimeError('robots/access policy prevents collection')
            # Download only publicly accessible pages; never retain page text containing seller names.
            page,finalpage,_=get(row['sourceUrl'],10000000)
            if any(t in finalpage.lower() for t in ['/verify/traffic/','/buyer/login/']):
                raise RuntimeError('Source page requires traffic verification or login; no bypass attempted')
            if 'shopee.' in urllib.parse.urlsplit(finalpage).netloc.lower():
                raise RuntimeError('Shopee source requires manual public-page verification; collection skipped')
            if any(t in page[:300000].decode('utf-8','ignore').lower() for t in ['cf-chl-platform','verify you are human','just a moment...']):
                raise RuntimeError('Access challenge encountered; no bypass attempted')
            data,finalimage,ctype=get(row['imageUrl'])
            with Image.open(io.BytesIO(data)) as im:
                fmt=im.format
                size=im.size
                im.verify()
            ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp','TIFF':'.tif'}.get(fmt)
            if not ext: raise RuntimeError('Unsupported original image format '+str(fmt))
            digest=hashlib.sha256(data).hexdigest()
            folder=DEST/row['model']/('\u6563\u7247' if row['appearance']=='bare' else '\u76d2\u88dd')
            folder.mkdir(parents=True,exist_ok=True)
            name='codex_20261124_'+row['model'].replace(' ','_')+'_'+digest[:10]+ext
            target=folder/name
            with target.open('xb') as f: f.write(data)
            assert sha(target)==digest
            page_text=page.decode('utf-8','ignore')
            imagebase=urllib.parse.urlsplit(row['imageUrl']).path.rsplit('/',1)[-1]
            row.update({'id':'web20261124:'+row['model']+':'+digest[:10],
                        'path':str(target),'sha256':digest,'originalFormat':fmt,
                        'downloadedSize':list(size),'bytes':len(data),'finalSourceUrl':finalpage,
                        'finalImageUrl':finalimage,'downloadedUtc':datetime.now(timezone.utc).isoformat(),
                        'imageToPageMatchVerified':imagebase in page_text,
                        'sourceDownloadedOriginalConfirmedByUser':False,
                        'independentUnitVerified':False,'trainable':False,'split':None,
                        'claudeReviewStatus':'pending','reencoded':False,'fetchStatus':'saved-original'})
            receipt=folder.parent/('pending_'+digest[:10]+'.json')
            save_new(receipt,row)
            row['pendingPath']=str(receipt)
        except Exception as e:
            row.update({'fetchStatus':'not-collected','error':str(e)})
        logs.append(row)
        print(json.dumps({k:row.get(k) for k in ['model','appearance','path','sha256','fetchStatus','error']},ensure_ascii=True),flush=True)
    save_new(OUT/(Path(inputfile).stem+'-fetch-results.json'),logs)


def audit(inputfile):
    rows=read(inputfile)
    refs=read(OUT/'formal-fingerprints.json')
    thumbs=np.load(OUT/'formal-thumbs.npz')['thumbs']
    identities=read(OUT/'formal-identity-index.json')
    peers=[]
    for p in DEST.rglob('codex_20261124_*'):
        if p.is_file() and p.suffix.lower() in ['.jpg','.png','.webp','.jpeg']:
            peers.append(fp(p))
    audited=[]
    for row in rows:
        if row.get('fetchStatus')!='saved-original': continue
        h,t=fp(Path(row['path']))
        matches=[]
        nearest=[]
        n=0
        for oh,ot in list(zip(refs,thumbs))+peers:
            if oh['path']==h['path']: continue
            n+=1
            dh=(int(h['dhash'])^int(oh['dhash'])).bit_count()
            mae=float(np.abs(t.astype(np.int16)-ot.astype(np.int16)).mean()) if dh<=8 else None
            same_sha=h['sha256']==oh['sha256']; same_pixel=h['pixelHash']==oh['pixelHash']
            if same_sha or same_pixel or (dh<=8 and mae<18):
                matches.append({'path':oh['path'],'shaMatch':same_sha,'pixelMatch':same_pixel,'dhashDistance':dh,'mae24':mae})
            nearest.append((dh,oh['path'],mae))
        identifier=row.get('reading',{}).get('fpo') or row.get('reading',{}).get('serial')
        hits=[]
        if identifier:
            needle=re.sub('[^A-Z0-9]','',identifier.upper())
            for r in identities:
                text=re.sub('[^A-Z0-9]','',(r['ocrText']+' '+str(r['entityGroup'])).upper())
                if needle in text: hits.append(r)
        row['fingerprint']=h
        row['dedup']={'formalReferences':1531,'otherPendingReferences':len(peers)-1,
                      'comparisons':n,'threshold':'SHA or EXIF-normalized pixel equality or (dHash<=8 AND 24x24 RGB MAE<18)',
                      'matches':matches,'nearestDhash':sorted(nearest)[:5]}
        row['identifierCheck']={'identifier':identifier,'matchesInKnownPlanGroupsAndOcr':hits,
              'limitation':'Legacy plan rows lack FPO fields; OCR is not a complete verified serial registry. Claude must visually cross-check same-model library photos.'}
        row['claudeReviewStatus']='pending'
        audited.append(row)
    save_new(OUT/(Path(inputfile).stem+'-audited.json'),audited)
    # Separate immutable review versions next to each model, never replace user files.
    for row in audited:
        save_new(Path(row['path']).parent.parent/('pending_'+row['sha256'][:10]+'_audited.json'),row)
    print(json.dumps({'audited':len(audited),'clean':[r['id'] for r in audited if not r['dedup']['matches']],
                     'duplicates':[r['id'] for r in audited if r['dedup']['matches']]}))


def verify():
    before=read(OUT/'protected-before.json')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        hashes=list(pool.map(sha,before))
    changed=[p for p,h in zip(before,hashes) if before[p]!=h]
    save_new(OUT/'protected-after.json',{'utc':datetime.now(timezone.utc).isoformat(),'checked':len(before),'changed':changed})
    print(json.dumps({'protectedChecked':len(before),'changed':changed}))


def inspect(inputfile):
    class Links(HTMLParser):
        def __init__(self): super().__init__(); self.urls=[]
        def handle_starttag(self,tag,attrs):
            attrs=dict(attrs)
            for k in ['src','href','srcset','data-src','content']:
                v=attrs.get(k,'')
                if any(x in v.lower() for x in ['.jpg','.png','.webp','image.php','shopify.com']): self.urls.append(v)
    cache={}
    for url in read(inputfile):
        try:
            access=robots(url,cache)
            if not access['allowed']: raise RuntimeError('robots/access policy prevents page inspection')
            data,final,_=get(url,10000000)
            parser=Links();parser.feed(data.decode('utf-8','ignore'))
            print(json.dumps({'url':url,'links':list(dict.fromkeys(parser.urls))[:100]},ensure_ascii=True))
        except Exception as e: print(json.dumps({'url':url,'error':str(e)}))


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('mode',choices=['prepare','fetch','audit','verify','inspect']);a.add_argument('input',nargs='?');args=a.parse_args()
    if args.mode in ['prepare','verify']: globals()[args.mode]()
    else: globals()[args.mode](args.input)
