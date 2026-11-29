"""Explicitly authorized second-round boxed admission; immutable baseline prefix."""
import argparse
import concurrent.futures
import copy
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from collect import OUT, ROOT, DATA, ARCHIVE, PLAN, PLAN_SHA, EXTS, read, sha, fp

RUN = ROOT/'models/cpu-vision/runs/20261125-box-r2-topup'
FINAL = OUT/'final-admission-list.json'
FORBIDDEN = ('e1d89bc3c6','aa90cffbd6','d73389c3d0','de0a856c77','ba820a8ae6','534d26b10a')
STRICT_DIRS = [DATA, ARCHIVE, ROOT/'models/cpu-vision', ROOT/'public', ROOT/'src',
               ROOT/'scripts/cpu_vision', ROOT/'data/cpu-library']

def now(): return datetime.now(timezone.utc).isoformat()
def save(p, obj):
    with Path(p).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2); f.write('\n')
def hashes(paths):
    paths=sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(map(str,paths),pool.map(sha,paths)))
def inventory():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS
                  and not p.relative_to(DATA).parts[0].startswith('_'))
def model(r): return r.get('model') or r.get('label') or Path(r['path']).parent.parent.name
def groups(rows,m,split=None):
    return {r.get('entityGroup') or r.get('jointGroup') or r['path'] for r in rows
            if model(r)==m and Path(r['path']).parent.name=='盒裝'
            and r.get('split') is not None and (split is None or r.get('split')==split)}
def verify_name(p):
    p=Path(p); assert p.parent.is_dir() and p.parent.parent.parent==DATA
    assert p.parent.name=='盒裝'
    assert not any(x.name.casefold()==p.name.casefold() or x.stem.casefold()==p.stem.casefold()
                   for x in p.parent.iterdir()), 'Filename collision; stop: '+str(p)
def protected_paths(strict=False):
    paths=set()
    for d in STRICT_DIRS + ([] if strict else [ROOT/'reports']):
        if d.exists(): paths.update(p.resolve() for p in d.rglob('*')
            if p.is_file() and RUN not in p.resolve().parents)
    for p in [ROOT/'.cache/cpu-vision/dataset.json',ROOT/'index.html',ROOT/'package.json',ROOT/'package-lock.json']:
        if p.is_file(): paths.add(p.resolve())
    if not strict:
        paths.update(Path(p).resolve() for p in read(PLAN.parent/'protected-before.json'))
    return {p for p in paths if RUN not in p.parents}
def protected_check(allowed=()):
    before=read(RUN/'protected-before.json')
    missing=[p for p in before if not Path(p).is_file()]
    actual=hashes(p for p in before if Path(p).is_file())
    changed=[p for p in actual if before[p]!=actual[p]]
    added=sorted(map(str,protected_paths(True)-{Path(p) for p in before}-{Path(p).resolve() for p in allowed}))
    result={'utc':now(),'filesChecked':len(before),'changed':changed,'missing':missing,
            'unexpectedAddedProtectedFiles':added,'allUnchanged':not(changed or missing or added),
            'newRunExcluded':str(RUN),'allowedNewFormalPaths':list(map(str,allowed)),
            'newReviewReportsAllowed':True}
    assert result['allUnchanged'], repr(result)
    return result

def make_list():
    assert sha(PLAN)==PLAN_SHA and len(read(PLAN)['rows'])==1573
    assert not RUN.exists() and not FINAL.exists()
    source=read(OUT/'approved-pending-v002.json'); rows=copy.deepcopy(source['rows'])
    assert len(rows)==55
    for r in rows: r['quotaRole']='quota'; r['countsTowardQuota']=True
    review=read(OUT/'claude-review-batch10.json')['rows']
    for prefix in ['0b4d77bc29','94fe86a0eb']:
        raw=next(r for r in read(OUT/'batch10.json')['rows'] if r['sha256'].startswith(prefix))
        r=copy.deepcopy(raw); cr=next(x for x in review if x['sha256prefix']==prefix)
        assert cr['verdict']=='pass'
        r.update(reading=cr['reading'], entityGroup='round2:'+r['model']+':'+cr['entityGroup'],
                 claudeVerdict='pass',codexVerdict='pass',claudeReviewRecord=str(OUT/'claude-review-batch10.json'),
                 claudeReviewDetails=cr,quotaRole='quota',countsTowardQuota=True)
        if prefix=='94fe86a0eb': r['sourceUrlSpecificity']='category-only'; r['reusedExistingPending']=True
        rows.append(r)
    for raw in read(OUT/'claude-r2-batch03.json')['rows']:
        r=copy.deepcopy(raw); prefix=r['sha256'][:10]
        assert prefix in ['e2669ad7fd','6ed835b068','21737c648d']
        extra=prefix=='21737c648d'
        r.update(claudeVerdict='pass',codexVerdict='pass',claudeReviewRecord=str(OUT/'claude-r2-batch03.json'),
                 claudeFinalDecisionRecord=str(OUT/'claude-review-batch10.json'),
                 quotaRole='extra' if extra else 'quota',countsTowardQuota=not extra)
        if prefix in ['21737c648d','6ed835b068']:
            r.update(userDecision='算，收',modelSkuStickerVisible=False,
                userDecisionEvidence='Direct current user authorization and Bridge main219/main220; visible Special Edition packaging accepted without visible SKU sticker.')
        rows.append(r)
    assert len(rows)==len({r['sha256'] for r in rows})==len({r['entityGroup'] for r in rows})==60
    assert Counter(r['quotaRole'] for r in rows)=={'quota':59,'extra':1}
    quota=Counter(r['model'] for r in rows if r['countsTowardQuota'])
    assert all(quota[q['model']]==q['requestedAdditionalGroups'] for q in source['quota'])
    bymodel={}; listing=[]
    for i,r in enumerate(rows,1):
        path=Path(r['path']).resolve(); assert path.parent==ARCHIVE/r['model']/'盒裝'
        assert sha(path)==r['sha256'] and not r['sha256'].startswith(FORBIDDEN)
        assert r['claudeVerdict'].startswith('pass')
        if r['model'] not in bymodel:
            folder=DATA/r['model']/'盒裝'; assert folder.is_dir()
            current=sorted(folder.iterdir()); pat=re.compile(re.escape(r['model']+'_盒裝_')+r'(\d+)$')
            numbers=[int(m.group(1)) for p in current if (m:=pat.fullmatch(p.stem))]
            bymodel[r['model']]=max(numbers,default=0)
            listing.append({'model':r['model'],'directory':str(folder),'existingNames':[p.name for p in current],
                            'maxExistingNumber':bymodel[r['model']]})
        bymodel[r['model']]+=1
        destination=DATA/r['model']/'盒裝'/f"{r['model']}_盒裝_{bymodel[r['model']]:03d}{path.suffix}"
        verify_name(destination)
        derived=bool(r.get('isDerived') or r.get('derivedFrom'))
        row={k:copy.deepcopy(r[k]) for k in [
            'id','model','sha256','sourceUrl','imageUrl','reading','entityGroup','claudeVerdict','codexVerdict',
            'claudeReviewRecord','claudeFinalDecisionRecord','codexReviewRecord','sourceBatch',
            'sourcePageVerified','imageToPageMatchVerified','sourcePageEvidence','sourceUrlSpecificity',
            'userDecision','userDecisionEvidence','modelSkuStickerVisible','reusedExistingPending',
            'sameShaNewCopyNotCounted','identityGroupingBasis','groupingNote','sameSourceSupportingViews',
            'derivedFrom','mustShareSplitWith','parentPath','parentSha256','cropBoxXYXY','coordinateSpace',
            'catalogRender','quotaRole','countsTowardQuota'] if k in r}
        row.update(index=i,path=str(path),sourcePath=str(path),destinationPath=str(destination),
            label=r['model'],appearance='boxed',storageCategory='盒裝',isDerived=derived,
            parentIncludedInRun=False,verdict='pass-derivative' if derived else 'pass',
            independentUnitVerified=False,countsAsIndependentCpu=False,countsAsNewGroup=True,
            countsAsNewAppearanceGroup=True,split='train',trainable=True,decision='use',
            userAuthorizedAdmission=True,trainingExecuted=False,reencodedDuringAdmission=False,
            identityLimit='Usable source/photo groups, not verified independent physical CPU counts.',
            claudeConfirmationBridgeMessages=[220],sourcePageVerified=r.get('sourcePageVerified',False),
            imageToPageMatchVerified=r.get('imageToPageMatchVerified',False))
        if not row['sourcePageVerified']:
            row.setdefault('userDecision','收；依使用者本次明列清單授權，保留來源頁未驗證狀態')
            row.setdefault('userDecisionEvidence','Direct human authorization for this exact 60-file admission; source page verification remains false.')
        if derived:
            assert all(row.get(k) is not None for k in ['derivedFrom','mustShareSplitWith','parentPath','parentSha256','cropBoxXYXY'])
            row.update(kind='盒裝裁切',cropPixelsEqualOriginalRegion=True,resized=False,retouched=False)
        rows[i-1]=row
    assert len({r['destinationPath'].casefold() for r in rows})==60
    assert next(r for r in rows if r['sha256'].startswith('1f3422dd58'))['path'].endswith('codex_20261125_i9-13900KS_1f3422dd58.jpg')
    save(FINAL,{'utc':now(),'authority':'Direct user authorization for 59 quota + 1 extra groups; train-only.',
        'baseline':{'path':str(PLAN),'sha256':PLAN_SHA,'rows':1573},'rows':rows,
        'summary':{'files':60,'quotaGroups':59,'extraGroups':1,'expectedRows':1633,'models':len(quota)},
        'exclusions':{'shaPrefixes':list(FORBIDDEN),'other':'All unlisted reserve/reject/uncertain/exploratory images and duplicate pending copies are excluded.'},
        'admissionExecuted':False,'trainingExecuted':False,
        'claudeCrossCheckRequiredBeforeCopy':True})
    save(OUT/'final-admission-naming-preflight.json',listing)
    print(json.dumps({'list':str(FINAL),'sha256':sha(FINAL),'summary':read(FINAL)['summary']},ensure_ascii=True),flush=True)

def compare(a,b):
    ah,at=a; bh,bt=b
    d=(int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae=float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean())
    sh,px=ah['sha256']==bh['sha256'],ah['pixelHash']==bh['pixelHash']
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':sh,'pixelMatch':px,
            'dhashDistance':d,'mae24Rgb':mae,'matchesThreshold':sh or px or (d<=8 and mae<18)}

def preflight():
    final=read(FINAL); old=read(PLAN)
    assert sha(PLAN)==PLAN_SHA and len(old['rows'])==1573 and len(final['rows'])==60
    assert not RUN.exists(), 'Existing run; inspect rather than overwrite.'
    RUN.mkdir()
    save(RUN/'protected-before.json',hashes(protected_paths()))
    save(RUN/'input-records.json',hashes([FINAL,OUT/'final-admission-naming-preflight.json',PLAN]
        +[p for p in OUT.glob('*.json') if any(s in p.name for s in ['claude-review','claude-r2','claude-crop','independent-audit'])]))
    paths=inventory(); registered={str(Path(r['path']).resolve()):r for r in old['rows']}
    assert len(paths)==1573 and set(map(str,paths))==set(registered),'Formal inventory differs from baseline.'
    refs=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(h,t) in enumerate(pool.map(fp,paths),1):
            assert h['sha256']==registered[h['path']]['sha256'], 'Old formal SHA mismatch.'
            refs.append((h,t))
            if i%400==0: print(json.dumps({'freshFormalDecoded':i,'of':1573}),flush=True)
    save(RUN/'latest-formal-fingerprints.json',[h for h,t in refs])
    candidates=[]; crops=[]
    for r in final['rows']:
        verify_name(r['destinationPath']); h,t=fp(r['sourcePath']); assert h['sha256']==r['sha256']
        candidates.append((h,t))
        if r['isDerived']:
            assert sha(r['parentPath'])==r['parentSha256']
            with Image.open(r['parentPath']) as pa, Image.open(r['sourcePath']) as ca:
                region=ImageOps.exif_transpose(pa).convert('RGB').crop(tuple(r['cropBoxXYXY']))
                child=ImageOps.exif_transpose(ca).convert('RGB')
                assert child.size==region.size and child.tobytes()==region.tobytes()
            crops.append({k:r[k] for k in ['id','sourcePath','sha256','parentPath','parentSha256','cropBoxXYXY','entityGroup','derivedFrom','mustShareSplitWith']})
    save(RUN/'crop-verification.json',{'rows':crops,'allExactExIfNormalizedPixelRegions':True})
    findings=[]; hits=[]
    for i, r in enumerate(final['rows']):
        formal=[compare(candidates[i],ref) for ref in refs]
        pair=[compare(candidates[i],candidates[j]) for j in range(i)]
        mh=[{'scope':'formal',**x} for x in formal if x['matchesThreshold']]+[{'scope':'batch',**x} for x in pair if x['matchesThreshold']]
        hits.extend([{'candidateSourcePath':r['sourcePath'],**x} for x in mh])
        findings.append({'id':r['id'],'model':r['model'],'fingerprint':candidates[i][0],'matches':mh,
            'nearestFormalByDhash':sorted(formal,key=lambda x:(x['dhashDistance'],x['mae24Rgb']))[:3]})
    save(RUN/'dedup-audit.json',{'utc':now(),'allReferencesFreshlyDecoded':True,'cacheUsed':False,
        'formalCount':1573,'candidateCount':60,'formalComparisons':1573*60,'batchComparisons':60*59//2,
        'threshold':{'sha256Equal':True,'exifNormalizedPixelHashEqual':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
        'implementation':'EXIF transpose RGB; pixel SHA256(RGB bytes + str(size)); Pillow default BICUBIC RGB resize9x8 then L; horizontal dHash LSB-first; RGB resize24x24 MAE.',
        'rows':findings,'unexpectedMatches':hits})
    assert not hits,'Duplicate detected. No copies executed.'
    save(RUN/'candidate-fingerprints.json',[h for h,t in candidates])
    save(RUN/'protected-preflight-check.json',protected_check())
    print(json.dumps({'preflightFingerprints':'pass','formal':1573,'candidate':60,'matches':0,'cropsVerified':len(crops)},ensure_ascii=True),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['list','preflight'])
    a=parser.parse_args();{'list':make_list,'preflight':preflight}[a.phase]()
