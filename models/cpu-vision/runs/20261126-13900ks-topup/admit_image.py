"""Two explicitly authorized i9-13900KS boxed source groups; no training."""
import argparse
import concurrent.futures
import copy
import hashlib
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

RUN=Path(__file__).resolve().parent
ROOT=RUN.parents[3]
DATA=Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE=Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
FOLDER=ARCHIVE/'i9-13900KS/盒裝'
DEST=DATA/'i9-13900KS/盒裝'
BASE=ROOT/'models/cpu-vision/runs/20261125-box-r2-topup/split-plan.json'
BASE_SHA='815d74115cdbc4956e5d60dc916cb602bd93c00069ee81b5783ee9286942ca46'
QUOTA=FOLDER/'user_20261126_13900KS_27dc6ac454.webp'
QUOTA_SHA='27dc6ac4546933fea9bbc6659802fa4c570cc033b03eca011157be7bc657ac5a'
PHOTO_PREFIXES=['60e4a8a762','5547b38af2','7c3e978422','7d3b2be6bf','80a9e13230','dde4f87604','cbb24ec977']
PHOTO_GROUP='user20261126:i9-13900KS:photo:club386-13900KS-Title'
QUOTA_GROUP='user20261126:i9-13900KS:sn:U2FG358703605'
SOURCE_URL='https://www.club386.com/intel-core-i9-13900ks-review-peak-power/'
EXTS={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
STRICT_DIRS=[DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',
             ROOT/'scripts/cpu_vision',ROOT/'data/cpu-library',Path('C:/Users/leo20/Desktop/被審滋料')]

def now(): return datetime.now(timezone.utc).isoformat()
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(name,value):
    with (RUN/name).open('x',encoding='utf-8') as f:
        json.dump(value,f,ensure_ascii=False,indent=2);f.write('\n')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()
def hash_paths(paths):
    paths=sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(map(str,paths),pool.map(sha,paths)))
def fp(p):
    p=Path(p).resolve()
    with Image.open(p) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB')
        gray=np.asarray(im.resize((9,8)).convert('L'))
        dh=sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(p),'sha256':sha(p),
            'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
            'dhash':str(dh),'dhashHex':format(dh,'016x'),'width':im.width,'height':im.height},np.asarray(im.resize((24,24)),dtype=np.uint8)
def compare(a,b):
    ah,at=a;bh,bt=b
    d=(int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae=float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean())
    sh,px=ah['sha256']==bh['sha256'],ah['pixelHash']==bh['pixelHash']
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':sh,'pixelMatch':px,
        'dhashDistance':d,'mae24Rgb':mae,'matchesThreshold':sh or px or (d<=8 and mae<18)}
def formal_inventory():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS
                  and not p.relative_to(DATA).parts[0].startswith('_'))
def protected_paths(strict=False):
    result=set()
    for d in STRICT_DIRS+([] if strict else [ROOT/'reports']):
        if d.exists():result.update(p.resolve() for p in d.rglob('*') if p.is_file() and RUN not in p.resolve().parents)
    if not strict:result.update(Path(p).resolve() for p in read(BASE.parent/'protected-before.json'))
    for p in [ROOT/'index.html',ROOT/'package.json',ROOT/'package-lock.json',ROOT/'.cache/cpu-vision/dataset.json']:
        if p.is_file():result.add(p.resolve())
    return {p for p in result if RUN not in p.parents}
def protected_check(allowed=()):
    snapshot=RUN/'protected-before-current.json'
    if not snapshot.exists():snapshot=RUN/'protected-before.json'
    before=read(snapshot)
    missing=[p for p in before if not Path(p).is_file()]
    current=hash_paths(p for p in before if Path(p).is_file())
    changed=[p for p in current if current[p]!=before[p]]
    added=sorted(map(str,protected_paths(True)-{Path(p) for p in before}-{Path(p).resolve() for p in allowed}))
    result={'utc':now(),'filesChecked':len(before),'changed':changed,'missing':missing,
        'unexpectedAdded':added,'allUnchanged':not(changed or missing or added),
        'snapshot':str(snapshot),
        'newRunExcluded':str(RUN),'allowedNewFormalPaths':list(map(str,allowed))}
    assert result['allUnchanged'],repr(result)
    return result
def check_name(p):
    p=Path(p);assert p.parent==DEST and DEST.is_dir()
    assert not any(q.name.casefold()==p.name.casefold() or q.stem.casefold()==p.stem.casefold() for q in DEST.iterdir()),'Filename collision: '+str(p)
def group_set(rows):
    return {r.get('entityGroup') or r.get('jointGroup') or r['path'] for r in rows
            if r['label']=='i9-13900KS' and Path(r['path']).parent.name=='盒裝' and r.get('split') is not None}

def preflight():
    assert not (RUN/'protected-before.json').exists(),'Existing preflight; inspect without overwriting.'
    assert sha(BASE)==BASE_SHA and len(read(BASE)['rows'])==1633
    assert sha(QUOTA)==QUOTA_SHA
    old=read(BASE);formals=old['rows'];registered={str(Path(r['path']).resolve()):r for r in formals}
    assert set(map(str,formal_inventory()))==set(registered) and len(registered)==1633
    save('protected-before.json',hash_paths(protected_paths()))
    copies=[]
    for prefix in PHOTO_PREFIXES:
        paths=[p for p in FOLDER.iterdir() if prefix in p.name and p.suffix.lower() in EXTS]
        assert len(paths)==1,(prefix,paths)
        h,_=fp(paths[0]);assert h['sha256'].startswith(prefix)
        copies.append({**h,'pixelArea':h['width']*h['height']})
    max_area=max(r['pixelArea'] for r in copies)
    largest=[r for r in copies if r['pixelArea']==max_area]
    selected=next(r for r in largest if r['sha256'].startswith('60e4a8a762'))
    assert (selected['width'],selected['height'])==(1500,1000)
    for r in copies:r.update(entityGroup=PHOTO_GROUP,status='selected-representative' if r['path']==selected['path'] else 'same-photo',
        includedInRun=r['path']==selected['path'],countsAsAdditionalGroup=False,representativePath=selected['path'])
    save('same-photo-reconciliation.json',{'utc':now(),'rows':copies,'copies':7,'sourceGroups':1,
        'selectedPath':selected['path'],'selectedSha256':selected['sha256'],
        'selectionRule':'Maximum EXIF-normalized pixel area; tie at1500x1000 between existing club386 JPEG and user WEBP resolved in favor of existing JPEG with recorded publisher image URL. No claim that file size proves quality.',
        'sourceUrl':SOURCE_URL,'userDecision':'也收','modelSkuStickerVisible':False,
        'previousTriageFilesUnmodified':True})
    rows=[{'id':'user20261126:i9-13900KS:27dc6ac454','sourcePath':str(QUOTA),'sha256':QUOTA_SHA,
        'entityGroup':QUOTA_GROUP,'reading':{'model':'i9-13900KS','productCode':'BX8071513900KS',
            'sSpec':'SRMBX','serialNumber':'U2FG358703605','fpo':'X247K745'},
        'quotaRole':'quota','countsTowardQuota':True,'sourceUrl':None,'providedBy':'user',
        'sourcePageVerified':False,'imageToPageMatchVerified':False,
        'sourceProvenance':'User pasted image; source URL unknown; no invented source URL.',
        'modelSkuStickerVisible':True,'claudeBridgeMessage':226},
        {'id':'user20261126:i9-13900KS:club386-60e4a8a762','sourcePath':selected['path'],'sha256':selected['sha256'],
        'entityGroup':PHOTO_GROUP,'reading':{'visibleText':'Intel Core i9 / 13TH GEN / SPECIAL EDITION',
            'modelAssignedByUser':'i9-13900KS','fullModelSkuVisible':False,'serialNumber':None,'fpo':None},
        'quotaRole':'extra','countsTowardQuota':False,'sourceUrl':SOURCE_URL,
        'imageUrl':'https://www.club386.com/wp-content/uploads/2023/01/13900KS-Title.jpg',
        'providedBy':'user','selectedFileDownloadedBy':'codex-web-research',
        'userProvidedSamePhotoPath':str(FOLDER/'user_20261126_13900KS_cbb24ec977.webp'),
        'sourcePageVerified':True,'imageToPageMatchVerified':True,
        'sourceVerificationBasis':'Historical public HTML discovery06/fetch09 evidence; not re-opened during admission.',
        'sourceEvidenceRecord':str(ROOT/'reports/cpu-web-boxed-round2-20261125/fetch09.json'),
        'userDecision':'也收','modelSkuStickerVisible':False,'claudeBridgeMessage':227}]
    existing=sorted(DEST.iterdir());pattern=re.compile(r'i9-13900KS_盒裝_(\d+)$')
    numbers=[int(m.group(1)) for p in existing if (m:=pattern.fullmatch(p.stem))]
    last=max(numbers,default=0)
    assert last==10,'Destination numbering changed; inspect before copying.'
    for i,r in enumerate(rows,last+1):
        dest=DEST/f"i9-13900KS_盒裝_{i:03d}{Path(r['sourcePath']).suffix}"
        check_name(dest);r['destinationPath']=str(dest)
        r.update(label='i9-13900KS',model='i9-13900KS',appearance='boxed',storageCategory='盒裝',
            independentUnitVerified=False,trainingExecuted=False,countsAsIndependentCpu=False,
            countsAsNewGroup=True,countsAsNewAppearanceGroup=True,verdict='pass',claudeVerdict='pass',codexVerdict='pass',
            claudeReviewRecord=str(RUN/'claude-review-evidence.json'),
            codexReviewRecord=str(RUN/'codex-independent-review.json'),
            isDerived=False,parentIncludedInRun=False,trainable=True,split='train',decision='use',
            userAuthorizedAdmission=True,sourceRequestedBy='user',reencodedDuringAdmission=False,
            identityLimit='Usable source-photo groups; distinct physical CPU units remain unverified.')
    save('naming-preflight.json',{'directory':str(DEST),'existingNames':[p.name for p in existing],
        'destinations':[r['destinationPath'] for r in rows],'conflicts':[],'exclusiveCreateRequired':True})
    formalpaths=[Path(r['path']).resolve() for r in formals]
    pending={p.resolve() for p in ARCHIVE.rglob('*') if p.is_file() and p.suffix.lower() in EXTS}
    pending.update(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS and str(p.resolve()) not in registered)
    reviewfolder=Path('C:/Users/leo20/Desktop/被審滋料')
    if reviewfolder.exists():pending.update(p.resolve() for p in reviewfolder.rglob('*') if p.is_file() and p.suffix.lower() in EXTS)
    refs=[];paths=formalpaths+sorted(pending)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(h,t) in enumerate(pool.map(fp,paths)):
            scope='formal' if i<1633 else 'pending'
            if scope=='formal':assert h['sha256']==formals[i]['sha256'],'Formal SHA mismatch.'
            refs.append(({'scope':scope,**h},t))
            if (i+1)%500==0:print(json.dumps({'freshlyDecoded':i+1,'total':len(paths)}),flush=True)
    save('latest-reference-fingerprints.json',[h for h,t in refs])
    candidatefps=[fp(r['sourcePath']) for r in rows]
    samephotos={r['path'] for r in copies};expected=[];unexpected=[];audited=[]
    for r,c in zip(rows,candidatefps):
        assert c[0]['sha256']==r['sha256'];r.update({k:v for k,v in c[0].items() if k!='path'})
        compared=[];matches=[]
        for reference in refs:
            if reference[0]['path']==str(Path(r['sourcePath']).resolve()):continue
            x={'scope':reference[0]['scope'],**compare(c,reference)}
            compared.append(x)
            if x['matchesThreshold']:
                allowed=r['quotaRole']=='extra' and x['scope']=='pending' and x['path'] in samephotos
                item={'candidateId':r['id'],'expectedSamePhoto':allowed,**x};matches.append(item)
                (expected if allowed else unexpected).append(item)
        audited.append({'id':r['id'],'fingerprint':c[0],'matches':matches,
            'nearestFormalByDhash':sorted([x for x in compared if x['scope']=='formal'],key=lambda x:(x['dhashDistance'],x['mae24Rgb']))[:5]})
    pair=compare(candidatefps[0],candidatefps[1])
    if pair['matchesThreshold']:unexpected.append({'scope':'candidate-pair',**pair})
    save('dedup-audit.json',{'utc':now(),'formalCount':1633,'pendingCount':len(pending),'candidateCount':2,
        'allImagesFreshlyDecoded':True,'cacheUsed':False,
        'threshold':{'sameShaOrExifNormalizedPixels':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
        'implementation':'EXIF transpose RGB; SHA256(RGB bytes+str(size)); default Pillow BICUBIC resize9x8 then L, horizontal dHash LSB-first; RGB24x24 default resize MAE.',
        'rows':audited,'candidatePair':pair,'expectedSamePhotoMatches':expected,'unexpectedMatches':unexpected})
    assert not unexpected,'Unexpected fingerprint match; no admission.'
    assert len(expected)==6,'Expected six pending copies; inspect discrepancy before admission.'
    same_model=[r for r in formals if r['label']=='i9-13900KS']
    observations={f'i9-13900KS_散片_{i:03d}.jpg':fpo for i,fpo in enumerate(
        ['L306E034','X306L078','X247K947','X249G831','X302N593','X249G831','X249L595','X323L491'],1)}
    observations.update({'web_20261122_batch2_d325.jpg':'X248H970','i9-13900KS_盒裝_009.jpg':'X322M165'})
    identityrows=[];identityhits=[]
    for r in same_model:
        visual=observations.get(Path(r['path']).name)
        metadata={k:r.get(k) for k in ['reading','entityGroup','jointGroup']}
        hits=[token for token in ['U2FG358703605','X247K745'] if token in json.dumps(metadata).upper() or token==visual]
        assert sha(r['path'])==r['sha256']
        item={'path':r['path'],'sha256':r['sha256'],'viewedOriginalResolutionThisAdmission':True,
            'visualFpo':visual,'serialNumber':None,'metadata':metadata,'candidateIdentityMatches':hits}
        if visual is None:item['readingLimitation']='No legible serial/FPO in this view; boxed008 has small rotated label, full code not transcribed with certainty.'
        identityrows.append(item)
        if hits:identityhits.append(item)
    save('identity-audit.json',{'candidateReading':rows[0]['reading'],'sameModelFormalCount':len(identityrows),
        'sameModelOriginals':identityrows,'matches':identityhits,'allOriginalsViewedThisAdmission':True,
        'specificDistinction':'Old bare003 reads X247K947, different from candidate X247K745.',
        'independentUnitVerified':False,'limitation':'No known readable match. Unreadable IDs and the accepted extra front photo cannot establish independent physical units.'})
    assert not identityhits,'Identity match; no admission.'
    save('codex-independent-review.json',{'utc':now(),'verdict':'pass','rows':[
        {'id':r['id'],'path':r['sourcePath'],'sha256':r['sha256'],'reading':r['reading'],
            'originalResolutionViewed':True,'cleanPhysicalPhoto':True,'watermarkOrDigitalRedactionDetected':False,
            'verdict':'pass','userDecision':r.get('userDecision'),'entityGroup':r['entityGroup']} for r in rows],
        'formalFingerprintMatches':0,'expectedPendingSamePhotoMatches':6,'unexpectedMatches':0,
        'identityAudit':str(RUN/'identity-audit.json'),'independentUnitVerified':False})
    displaced=next(r for r in formals if r['sha256'].startswith('6ed835b068'))
    replacement={'previousSha256':displaced['sha256'],'previousPath':displaced['path'],
        'previousEntityGroup':displaced['entityGroup'],'recordedPreviousQuotaRole':displaced['quotaRole'],
        'effectiveRoleForCurrentQuotaAccounting':'extra','replacementSha256':QUOTA_SHA,
        'replacementEntityGroup':QUOTA_GROUP,'newRole':'quota',
        'scope':'New-run accounting annotation only; no edit to any old file, old run, or first1633 rows.',
        'reason':'User requests visible SKU/serial label as quota representative; previously accepted generic Special Edition remains admitted.'}
    save('quota-role-reconciliation.json',replacement)
    save('admission-plan.json',{'utc':now(),'baseline':{'path':str(BASE),'sha256':BASE_SHA,'rows':1633},
        'authority':'Direct current human authorization; Claude main226/main227 are review evidence only.',
        'rows':rows,'quotaRoleReconciliation':replacement,'trainingExecuted':False})
    save('protected-preflight-check.json',protected_check())
    print(json.dumps({'preflight':'pass','formalReferences':1633,'pendingReferences':len(pending),
        'expectedSamePhotoMatches':6,'unexpectedMatches':0,'destinations':[r['destinationPath'] for r in rows]},ensure_ascii=True),flush=True)

def admit():
    assert not (RUN/'copy-ledger.json').exists() and not (RUN/'split-plan.json').exists(),'Existing admission; do not repeat.'
    plan=read(RUN/'admission-plan.json');old=read(BASE);rows=copy.deepcopy(plan['rows'])
    assert sha(BASE)==BASE_SHA and len(old['rows'])==1633 and len(rows)==2
    assert read(RUN/'codex-independent-review.json')['verdict']=='pass'
    dedup=RUN/'dedup-audit-current.json'
    if not dedup.exists():dedup=RUN/'dedup-audit.json'
    assert not read(dedup)['unexpectedMatches'] and not read(RUN/'identity-audit.json')['matches']
    save('protected-immediately-before-copy.json',protected_check())
    assert set(map(str,formal_inventory()))=={str(Path(r['path']).resolve()) for r in old['rows']}
    assert len(read(RUN/'claude-review-evidence.json')['messages'])==2
    for r in rows:check_name(r['destinationPath']);assert sha(r['sourcePath'])==r['sha256']
    assert shutil.disk_usage(DATA).free>2*sum(Path(r['sourcePath']).stat().st_size for r in rows)
    receipts=[]
    for i,r in enumerate(rows,1):
        src=Path(r['sourcePath']);dest=Path(r['destinationPath']);check_name(dest)
        with src.open('rb') as s,dest.open('xb') as d:shutil.copyfileobj(s,d)
        assert sha(dest)==sha(src)==r['sha256']
        h,_=fp(dest);assert all(h[k]==r[k] for k in ['sha256','pixelHash','dhash','width','height'])
        receipt={'utc':now(),'id':r['id'],'sourcePath':str(src),'destinationPath':str(dest),
            'sha256':r['sha256'],'entityGroup':r['entityGroup'],'split':'train',
            'exclusiveCreate':True,'copiedBytesWithoutReencoding':True,'postCopyShaVerified':True,
            'postCopyPixelAndDhashVerified':True,'bytes':dest.stat().st_size}
        save(f'copy-receipt-{i:02d}.json',receipt);receipts.append(receipt)
        r.update(path=str(dest),file=dest.relative_to(DATA).as_posix(),relative=dest.relative_to(DATA).as_posix(),
            origin='new',key='new:'+r['sha256'],jointGroup='entity:'+r['entityGroup'],
            admissionStatus='admitted-user-authorized',admissionExecuted=True,
            reason='Train-only top-up; frozen1633 prefix unchanged.',inferenceExecutedDuringAdmission=False)
    combined=copy.deepcopy(old['rows'])+rows
    assert combined[:1633]==old['rows'] and len(combined)==1635
    assert all(r['split']=='train' and not r['independentUnitVerified'] and not r['trainingExecuted'] for r in rows)
    assert {r['entityGroup'] for r in rows}=={QUOTA_GROUP,PHOTO_GROUP}
    assert not ({r['entityGroup'] for r in rows}&{r.get('entityGroup') for r in old['rows']})
    changes={'model':'i9-13900KS','category':'盒裝','usableGroupsBefore':len(group_set(old['rows'])),
        'usableGroupsAfter':len(group_set(combined)),'newGroups':2,'newQuotaGroups':1,'newExtraGroups':1,
        'countsAreNotVerifiedPhysicalCpuCounts':True}
    assert changes['usableGroupsBefore']==3 and changes['usableGroupsAfter']==5
    new={'planOnly':True,'trainingExecuted':False,'baseline':plan['baseline'],
        'summary':{'oldRows':1633,'newRows':2,'registeredTotal':1635,'newTrain':2,'newValidation':0,
            'newTest':0,'newHoldout':0,'oldRowsChanged':0,'oldRowsMovedSplit':0},'rows':combined}
    manifest={'utc':now(),'rows':rows,'quotaRoleReconciliation':plan['quotaRoleReconciliation'],
        'samePhotoReconciliation':str(RUN/'same-photo-reconciliation.json'),
        'identityLimit':'Usable source-photo groups, not proven distinct physical units.',
        'trainingExecuted':False}
    save('manifest-topup.json',manifest);save('split-plan.json',new);save('copy-ledger.json',receipts)
    save('group-count-changes.json',changes)
    actual=formal_inventory();assert len(actual)==1635 and set(map(str,actual))=={str(Path(r['path']).resolve()) for r in combined}
    for r in combined:assert sha(r['path'])==r['sha256']
    for r in read(RUN/'same-photo-reconciliation.json')['rows']:assert sha(r['path'])==r['sha256']
    assert read(RUN/'split-plan.json')['rows'][:1633]==read(BASE)['rows'] and sha(BASE)==BASE_SHA
    after=protected_check([r['destinationPath'] for r in rows]);save('protected-after.json',after)
    complete={'utc':now(),'formalCopies':2,'registeredFormalTotal':1635,'prefix1633ExactlyEqual':True,
        'allNewSplits':'train','copies':receipts,'splitPlan':str(RUN/'split-plan.json'),
        'splitPlanSha256':sha(RUN/'split-plan.json'),'groupCountChanges':changes,
        'protectedFilesUnchanged':after['filesChecked'],'protectedChanged':[],'protectedMissing':[],
        'unexpectedFingerprintMatches':0,'expectedPendingSamePhotoMatches':6,
        'allPendingSourcesUnchanged':True,'oldRunsModelsAndWebsiteUnchanged':True,
        'trainingExecuted':False,'packagesInstalled':False,'filesDeletedOrMoved':False,'commitOrPushPerformed':False}
    save('admission-complete.json',complete)
    lines=['# i9-13900KS 盒裝補圖入庫','',
        '新增 2 檔全 train，正式總列數1635；前1633列逐列逐欄完全相同。盒裝可用來源組3→5，非已證實獨立實體CPU數。','',
        f"Split plan：`{RUN/'split-plan.json'}`",f"SHA-256：`{sha(RUN/'split-plan.json')}`",'',
        '| 新檔 | SHA-256 | 角色 |','|---|---|---|']
    for r in rows:lines.append(f"| {r['path']} | `{r['sha256']}` | {r['quotaRole']} |")
    lines+=['',f"Protected {after['filesChecked']}檔：changed=0、missing=0、unexpectedAdded=0。",
        '1633正式圖及全部待審去重：正式0命中、預期same-photo6個、非預期0命中。',
        'Special Edition最大尺寸1500×1000並列：選有club386來源紀錄的既有JPG，其他6個複本只標same-photo。',
        '27dc取代6ed8配額角色，只記於本run manifest；6ed8圖檔及舊run與舊plan列完全未動。',
        '未訓練、未安裝、未刪除或移動、未commit/push。']
    with (RUN/'admission-report.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(complete,ensure_ascii=True),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('phase',choices=['preflight','admit']);a=p.parse_args()
    {'preflight':preflight,'admit':admit}[a.phase]()
