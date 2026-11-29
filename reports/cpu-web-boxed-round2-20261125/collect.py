"""Second-round boxed-photo research. Writes pending originals and new reports only."""
import argparse
import concurrent.futures
import hashlib
import html
import io
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
DATA=Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE=Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
PLAN=ROOT/'models/cpu-vision/runs/20261125-u245-topup/split-plan.json'
PLAN_SHA='b7298092a20ff1dccc7a4b77e2cd2e65d9e3449e1cc87414b1eacac3a863ddae'
EXTS={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p,obj):
    with Path(p).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def fp(p):
    with Image.open(p) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB')
        gray=np.asarray(im.resize((9,8)).convert('L'))
        dh=sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(Path(p).resolve()),'sha256':sha(p),'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
                'dhash':str(dh),'width':im.width,'height':im.height},np.asarray(im.resize((24,24)),dtype=np.uint8)
def get(url,limit=20000000):
    assert urllib.parse.urlsplit(url).scheme in {'https','http'}
    assert 'facebook.com' not in (urllib.parse.urlsplit(url).hostname or '')
    req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'*/*'})
    with urllib.request.urlopen(req,timeout=35) as r:
        b=r.read(limit+1)
        assert len(b)<=limit,'Response too large'
        return b,r.geturl(),r.headers.get('Content-Type',''),r.status
def prepare():
    assert sha(PLAN)==PLAN_SHA and len(read(PLAN)['rows'])==1573
    paths={Path(p) for p in read(PLAN.parent/'protected-before.json')}
    for directory in [DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',ROOT/'data/cpu-library']:
        if directory.exists():paths.update(p.resolve() for p in directory.rglob('*') if p.is_file())
    paths=sorted(paths)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        before=dict(zip(map(str,paths),pool.map(sha,paths)))
    save(OUT/'protected-before.json',before)
    rows=read(PLAN)['rows']; formal_paths=[Path(r['path']) for r in rows]
    pending_paths=sorted(p for p in ARCHIVE.rglob('*') if p.is_file() and p.suffix.lower() in EXTS)
    refs=[];thumbs=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(h,t) in enumerate(pool.map(fp,formal_paths+pending_paths)):
            if i<len(rows):assert h['sha256']==rows[i]['sha256']
            refs.append({'scope':'formal' if i<len(rows) else 'pending',**h});thumbs.append(t)
    save(OUT/'reference-fingerprints.json',refs)
    with (OUT/'reference-thumbs.npz').open('xb') as f:np.savez_compressed(f,thumbs=np.stack(thumbs))
    save(OUT/'baseline.json',{'plan':str(PLAN),'sha256':PLAN_SHA,'formalRows':len(rows),
        'pendingReferences':len(pending_paths),'protectedFiles':len(before),'admissionExecuted':False,'trainingExecuted':False})
    print(json.dumps(read(OUT/'baseline.json'),ensure_ascii=True),flush=True)
def discover(inputfile,outputfile):
    def one(r):
        result=dict(r)
        try:
            b,final,ctype,status=get(r['sourceUrl'])
            text=html.unescape(b.decode('utf-8','replace')).replace('\\/','/')
            for a,z in [('\\u002F','/'),('\\u002f','/'),('\\u003A',':'),('\\u0026','&')]:text=text.replace(a,z)
            text=urllib.parse.unquote(text)
            assert not any(x in text[:400000].lower() for x in ['cf-chl-platform','verify you are human','just a moment...','verify/traffic/']), 'Challenge page; try another source'
            urls=re.findall(r'https?://[^\s<>"\'\\]+',text)
            urls=[u for u in urls if re.search(r'\.(jpg|jpeg|png|webp)(\?|$)',u,re.I)]
            urls += [urllib.parse.urljoin(final,u) for u in re.findall(r'(?:src|href|data-src)=["\']([^"\']+\.(?:jpe?g|png|webp)(?:\?[^"\']*)?)["\']',text,re.I)]
            item=re.search(r'/item/(m\d+)',r['sourceUrl'])
            if item:urls=[u for u in urls if item.group(1) in u and 'mercdn' in u]
            if 'paypayfleamarket.yahoo.co.jp/item/' in r['sourceUrl']:
                urls=[u for u in urls if u.startswith('https://auctions.c.yimg.jp/')]
            urls=list(dict.fromkeys(u.replace('&amp;','&') for u in urls if not any(k in u.lower() for k in ['/profiles/','avatar','author','logo.','icon.'])))
            result.update({'status':'public-page','httpStatus':status,'finalUrl':final,'pageSha256':hashlib.sha256(b).hexdigest(),
                           'contentType':ctype,'imageUrls':urls[:150],
                           'galleryUrls':list(dict.fromkeys(urllib.parse.urljoin(final,u) for u in re.findall(r'href=["\']([^"\']+)["\']',text)
                               if '/img/' in u and '.html' in u))[:60]})
        except Exception as e:result.update({'status':'unavailable','error':str(e)})
        return result
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:results=list(pool.map(one,read(inputfile)))
    save(outputfile,results)
    print(json.dumps([{**{k:r.get(k) for k in ['model','sourceUrl','status','error']},'imageCount':len(r.get('imageUrls',[])),'firstImages':r.get('imageUrls',[])[:2],'galleryCount':len(r.get('galleryUrls',[]))} for r in results],ensure_ascii=True),flush=True)
def fetch(inputfile,outputfile):
    results=[]
    for item in read(inputfile):
        r=dict(item)
        try:
            b,final,ctype,status=get(r['imageUrl'])
            with Image.open(io.BytesIO(b)) as im:
                fmt,size=im.format,im.size;im.verify()
            ext={'JPEG':'.jpg','PNG':'.png','WEBP':'.webp'}[fmt]
            assert min(size)>=250,'Too small'
            h=hashlib.sha256(b).hexdigest()
            folder=ARCHIVE/r['model']/'盒裝';folder.mkdir(parents=True,exist_ok=True)
            path=folder/('codex_r2_20261125_'+r['model'].replace(' ','_')+'_'+h[:10]+ext)
            if path.exists():assert sha(path)==h
            else:
                with path.open('xb') as f:f.write(b)
            r.update({'id':'codexr2:'+r['model']+':'+h[:10],'path':str(path),'sha256':h,'size':list(size),
                'appearance':'boxed','providedBy':'codex-web-research','reencoded':False,'fetchStatus':'saved-original',
                'downloadedBytes':len(b),'imageResponseStatus':status,'finalImageUrl':final,
                'trainable':False,'split':None,'claudeReviewStatus':'pending','claudeVerdict':'pending',
                'independentUnitVerified':False,'sourceDownloadedOriginalConfirmedByUser':False})
        except Exception as e:r.update({'fetchStatus':'not-collected','error':str(e)})
        results.append(r)
    save(outputfile,results)
    print(json.dumps([{k:r.get(k) for k in ['model','fetchStatus','sha256','size','path','error']} for r in results],ensure_ascii=True),flush=True)
def audit(inputfile,outputfile):
    refs=read(OUT/'reference-fingerprints.json');thumbs=np.load(OUT/'reference-thumbs.npz')['thumbs']
    known={r['path'] for r in refs}
    extra=sorted(p for p in ARCHIVE.rglob('*') if p.is_file() and p.suffix.lower() in EXTS and str(p.resolve()) not in known)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:additional=list(pool.map(fp,extra))
    all_refs=list(zip(refs,thumbs))+[({'scope':'pending',**h},t) for h,t in additional]
    rows=read(inputfile);rows=rows['rows'] if isinstance(rows,dict) else rows
    results=[]
    for r in rows:
        h,t=fp(r['path']);assert h['sha256']==r['sha256']
        matches=[]
        for oh,ot in all_refs:
            if oh['path']==h['path']:continue
            d=(int(h['dhash'])^int(oh['dhash'])).bit_count()
            mae=float(np.abs(t.astype(np.int16)-ot.astype(np.int16)).mean()) if d<=8 else None
            if h['sha256']==oh['sha256'] or h['pixelHash']==oh['pixelHash'] or (d<=8 and mae<18):
                matches.append({'scope':oh['scope'],'path':oh['path'],'sha256':oh['sha256'],
                                'shaMatch':h['sha256']==oh['sha256'],'pixelMatch':h['pixelHash']==oh['pixelHash'],'dhashDistance':d,'mae24Rgb':mae})
        results.append({**r,'codexFingerprint':h,'codexDedup':{'formalReferences':1573,'totalReferences':len(all_refs)-1,'matches':matches},
                        'trainable':False,'split':None,'independentUnitVerified':False})
    save(outputfile,{'date':'2026-11-25','baselinePlan':str(PLAN),'baselineSha256':PLAN_SHA,
        'authority':'Direct user instruction and Bridge main188; pending only','rows':results,
        'admissionExecuted':False,'trainingExecuted':False})
    print(json.dumps([{'id':r['id'],'matches':r['codexDedup']['matches']} for r in results],ensure_ascii=True),flush=True)
def protected_check(outputfile):
    before=read(OUT/'protected-before.json');missing=[p for p in before if not Path(p).is_file()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        current=dict(zip([p for p in before if Path(p).is_file()],pool.map(sha,[p for p in before if Path(p).is_file()])))
    changed=[p for p in current if before[p]!=current[p]]
    result={'filesChecked':len(before),'changed':changed,'missing':missing,'planSha256':sha(PLAN),
            'allUnchanged':not changed and not missing and sha(PLAN)==PLAN_SHA,'trainingExecuted':False,'admissionExecuted':False}
    save(outputfile,result);assert result['allUnchanged'];print(json.dumps(result),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['prepare','discover','fetch','audit','protected'])
    p.add_argument('input',nargs='?');p.add_argument('output',nargs='?');a=p.parse_args()
    if a.action=='prepare':prepare()
    elif a.action=='protected':protected_check(a.input)
    else:{'discover':discover,'fetch':fetch,'audit':audit}[a.action](a.input,a.output)
