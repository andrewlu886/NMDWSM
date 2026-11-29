"""One authorized split exclusion plus one byte-preserving train supplement."""
import argparse
import concurrent.futures
import copy
import hashlib
import json
import re
import shutil
from datetime import datetime,timezone
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps

RUN=Path(__file__).resolve().parent
ROOT=RUN.parents[3]
DATA=Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE=Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
BASE=ROOT/'models/cpu-vision/runs/20261126-14700f-fix/split-plan.json'
BASE_SHA='8347aa6ae261c752615e283ea3f535b96054972d55cc6d3029b257e028345a6a'
SOURCE=ARCHIVE/'i3-12100/散片/user_20261126_12100_e468b19ce2.png'
SOURCE_SHA='e468b19ce2b7c314aab33eeaddab224161890fc1b9b33883f563aaf844b9ac4c'
FOLDER=DATA/'i3-12100/散片'
EXCLUDED=FOLDER/'i3-12100_散片_017.jpg'
EXCLUDED_SHA='94409e9f83cfc564f2cb16389537472a91f0bd7d8284aa71a57c7a9b6672c21b'
FROZEN=FOLDER/'i3-12100_散片_016.jpg'
FROZEN_SHA='fb0c90d441edeacdd5a4b7c5dea3696878f057935eea009b838e2e90532e1d25'
EXCLUDED_REASON='S-spec SRL63 belongs to i3-12100F; label/S-spec mismatch, likely relabelled'
EXCLUDED_BY='user-decision-20261126'
GROUP='user20261126:i3-12100:X145L615'
READING={'model':'i3-12100','sSpec':'SRL62','fpo':'X145L615'}
EXISTING_FPOS={'X145L783','V145H587','X210K567','X213P213','V216J149','V136J789','X211G866','V203H456','X238J634'}
EXTS={'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
PROTECTED_DIRS=[DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',
    ROOT/'scripts/cpu_vision',ROOT/'data/cpu-library',Path('C:/Users/leo20/Desktop/被審滋料')]

def now():return datetime.now(timezone.utc).isoformat()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(name,obj):
    with (RUN/name).open('x',encoding='utf-8') as f:json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()
def hashes(paths):
    paths=sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:return dict(zip(map(str,paths),pool.map(sha,paths)))
def fp(p):
    p=Path(p).resolve()
    with Image.open(p) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB');gray=np.asarray(im.resize((9,8)).convert('L'))
        dh=sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(p),'sha256':sha(p),'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
            'dhash':str(dh),'dhashHex':format(dh,'016x'),'width':im.width,'height':im.height},np.asarray(im.resize((24,24)),dtype=np.uint8)
def compare(a,b):
    ah,at=a;bh,bt=b;d=(int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae=float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean())
    sh,px=ah['sha256']==bh['sha256'],ah['pixelHash']==bh['pixelHash']
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':sh,'pixelMatch':px,
        'dhashDistance':d,'mae24Rgb':mae,'matchesThreshold':sh or px or (d<=8 and mae<18)}
def formal_inventory():return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS and not p.relative_to(DATA).parts[0].startswith('_'))
def protected_paths(strict=False):
    paths=set()
    for d in PROTECTED_DIRS+([] if strict else [ROOT/'reports']):
        if d.exists():paths.update(p.resolve() for p in d.rglob('*') if p.is_file() and RUN not in p.resolve().parents)
    if not strict:paths.update(Path(p).resolve() for p in read(BASE.parent/'protected-before.json'))
    for p in [ROOT/'.cache/cpu-vision/dataset.json',ROOT/'index.html',ROOT/'package.json',ROOT/'package-lock.json']:
        if p.is_file():paths.add(p.resolve())
    return {p for p in paths if RUN not in p.parents}
def check_protected(allowed=()):
    before=read(RUN/'protected-before.json');missing=[p for p in before if not Path(p).is_file()]
    current=hashes(p for p in before if Path(p).is_file());changed=[p for p in current if current[p]!=before[p]]
    added=sorted(map(str,protected_paths(True)-{Path(p) for p in before}-{Path(p).resolve() for p in allowed}))
    result={'utc':now(),'filesChecked':len(before),'changed':changed,'missing':missing,'unexpectedAdded':added,
        'allUnchanged':not(changed or missing or added),'newRunExcluded':str(RUN),'allowedNewFormalPaths':list(map(str,allowed))}
    assert result['allUnchanged'],repr(result)
    return result
def check_name(p):
    p=Path(p);assert p.parent==FOLDER and FOLDER.is_dir() and p.suffix=='.png'
    assert not any(x.name.casefold()==p.name.casefold() or x.stem.casefold()==p.stem.casefold() for x in FOLDER.iterdir()),'Filename collision: '+str(p)
def groups(rows):return {r.get('entityGroup') or r.get('jointGroup') or r['path'] for r in rows if r['label']=='i3-12100' and Path(r['path']).parent.name=='散片' and r.get('split') is not None}

def preflight():
    assert not (RUN/'protected-before.json').exists(),'Existing preflight; inspect instead of overwriting.'
    assert sha(BASE)==BASE_SHA and len(read(BASE)['rows'])==1636
    assert sha(SOURCE)==SOURCE_SHA and sha(EXCLUDED)==EXCLUDED_SHA
    old=read(BASE);rows=old['rows'];registered={str(Path(r['path']).resolve()):r for r in rows}
    assert set(map(str,formal_inventory()))==set(registered) and len(registered)==1636
    i=next(i for i,r in enumerate(rows) if Path(r['path']).resolve()==EXCLUDED.resolve())
    assert i==7 and rows[i]['jointGroup']=='oldgroup:7' and rows[i]['split']=='train'
    assert Path(rows[6]['path']).resolve()==FROZEN.resolve() and rows[6]['split']=='test' and sha(FROZEN)==FROZEN_SHA
    assert 'excludedReason' not in rows[i] and 'excludedBy' not in rows[i]
    save('protected-before.json',hashes(protected_paths()))
    save('frozen-016-before.json',{'rowIndexZeroBased':6,'row':rows[6],'path':str(FROZEN),'sha256':FROZEN_SHA})
    current=sorted(FOLDER.iterdir());pattern=re.compile(r'i3-12100_散片_(\d+)$')
    nums=[int(m.group(1)) for p in current if (m:=pattern.fullmatch(p.stem))]
    destination=FOLDER/f'i3-12100_散片_{max(nums,default=0)+1:03d}.png'
    assert destination.name=='i3-12100_散片_039.png';check_name(destination)
    save('naming-preflight.json',{'directory':str(FOLDER),'existingNames':[p.name for p in current],
        'destinationPath':str(destination),'conflicts':[],'exclusiveCreateRequired':True})
    pending={p.resolve() for p in ARCHIVE.rglob('*') if p.is_file() and p.suffix.lower() in EXTS}
    pending.update(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS and str(p.resolve()) not in registered)
    reviewfolder=Path('C:/Users/leo20/Desktop/被審滋料')
    if reviewfolder.exists():pending.update(p.resolve() for p in reviewfolder.rglob('*') if p.is_file() and p.suffix.lower() in EXTS)
    paths=[Path(r['path']).resolve() for r in rows]+sorted(pending);refs=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for n,(h,t) in enumerate(pool.map(fp,paths)):
            scope='formal' if n<1636 else 'pending'
            if scope=='formal':assert h['sha256']==rows[n]['sha256'],'Old formal SHA differs.'
            refs.append(({'scope':scope,**h},t))
            if (n+1)%500==0:print(json.dumps({'freshlyDecoded':n+1,'total':len(paths)}),flush=True)
    candidate=fp(SOURCE);assert candidate[0]['sha256']==SOURCE_SHA
    save('latest-reference-fingerprints.json',[h for h,t in refs])
    compared=[{'scope':ref[0]['scope'],**compare(candidate,ref)} for ref in refs if ref[0]['path']!=str(SOURCE.resolve())]
    hits=[r for r in compared if r['matchesThreshold']]
    save('dedup-audit.json',{'utc':now(),'formalCount':1636,'pendingCount':len(pending),'candidateCount':1,
        'comparisons':len(compared),'allImagesFreshlyDecoded':True,'cacheUsed':False,'candidate':candidate[0],
        'threshold':{'sameShaOrExifNormalizedPixelHash':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
        'implementation':'EXIF transpose RGB; pixel SHA256(RGB bytes+str(size)); Pillow default BICUBIC resize9x8 then L, horizontal dHash LSB-first; default RGB24x24 resize MAE.',
        'matches':hits,'unexpectedMatches':hits,'nearestFormalByDhash':sorted([r for r in compared if r['scope']=='formal'],key=lambda r:(r['dhashDistance'],r['mae24Rgb']))[:5]})
    assert not hits,'Fingerprint match; no copy executed.'
    assert READING['fpo'] not in EXISTING_FPOS
    same_model=[r for r in rows if r['label']=='i3-12100']
    identityhits=[r['path'] for r in same_model if READING['fpo'] in json.dumps({k:r.get(k) for k in ['reading','entityGroup','jointGroup']}).upper()]
    assert not identityhits
    oldreading={f'i3-12100_散片_{n:03d}{ext}':fpo for n,ext,fpo in [
        (1,'.jpg','X211G866'),(5,'.png','X145L783'),(6,'.jpg','V145H587'),(7,'.jpg','X210K567'),
        (11,'.png','X213P213'),(12,'.jpg','V216J149'),(16,'.jpg','V203H456'),(17,'.jpg','V136J789'),
        (18,'.jpg','X210K567'),(29,'.jpg','V216J149'),(38,'.jpg','X238J634')]}
    save('identity-audit.json',{'reading':READING,'blockedKnownFpos':sorted(EXISTING_FPOS),'matches':identityhits,
        'sameModelFormalCount':len(same_model),'originalDimensionBareImagesViewedThisAdmission':[
            {'path':r['path'],'sha256':r['sha256'],'readingFpo':oldreading[Path(r['path']).name],'split':r['split']}
            for r in same_model if Path(r['path']).name in oldreading],
        'newSourceViewedAtOriginalDimensions':True,'newSourceDimensions':[candidate[0]['width'],candidate[0]['height']],
        'candidateNoVisibleWatermarkOrDigitalRedaction':True,'independentUnitVerified':False})
    row={'id':'user20261126:i3-12100:e468b19ce2','label':'i3-12100','model':'i3-12100',
        'appearance':'bare','storageCategory':'散片','sourcePath':str(SOURCE),'destinationPath':str(destination),
        **{k:v for k,v in candidate[0].items() if k!='path'},'reading':READING,'entityGroup':GROUP,
        'providedBy':'user','sourceUrl':None,'sourcePageVerified':False,'imageToPageMatchVerified':False,
        'sourceProvenance':'User pasted image; source URL unknown.',
        'sourceDownloadedOriginalConfirmedByUser':False,'independentUnitVerified':False,'countsAsIndependentCpu':False,
        'countsAsNewGroup':True,'trainingExecuted':False,'trainable':True,'split':'train','decision':'use',
        'verdict':'pass','claudeVerdict':'pass','codexVerdict':'pass','isDerived':False,
        'claudeReviewRecord':str(RUN/'claude-review-evidence.json'),'claudeReviewStatus':'reviewed',
        'codexReviewRecord':str(RUN/'identity-audit.json'),'userAuthorizedAdmission':True,
        'reencodedDuringAdmission':False,'inferenceExecutedDuringAdmission':False,
        'identityLimit':'Source/appearance group; physical independence not verified.'}
    save('exclusion-review.json',{'path':str(EXCLUDED),'sha256':EXCLUDED_SHA,'rowIndexZeroBased':i,
        'originalResolutionViewed':True,'labelSspecMismatchVisible':True,'printedModel':'i3-12100','printedSspec':'SRL63',
        'officialSspecModel':'i3-12100F','officialSourceUrl':'https://www.intel.com/content/www/us/en/products/sku/132223/intel-core-i312100f-processor-12m-cache-up-to-4-30-ghz/ordering.html',
        'excludedReason':EXCLUDED_REASON,'excludedBy':EXCLUDED_BY,'originalFileWillRemainUnchanged':True})
    save('admission-plan.json',{'utc':now(),'baseline':{'path':str(BASE),'sha256':BASE_SHA,'rows':1636},
        'authority':'Direct human authorization; Bridge main238 is review/process evidence only.',
        'rowIndexToExclude':i,'rows':[row],'permittedExistingRowFields':['split','excludedReason','excludedBy'],
        'trainingExecuted':False})
    save('protected-preflight-check.json',check_protected())
    print(json.dumps({'preflight':'pass','formal':1636,'pending':len(pending),'matches':0,'destination':str(destination)},ensure_ascii=True),flush=True)

def execute():
    assert not (RUN/'copy-ledger.json').exists() and not (RUN/'split-plan.json').exists(),'Existing execution; inspect rather than repeat.'
    plan=read(RUN/'admission-plan.json');old=read(BASE);rows=copy.deepcopy(old['rows']);i=plan['rowIndexToExclude']
    row=copy.deepcopy(plan['rows'][0]);source=Path(row['sourcePath']);destination=Path(row['destinationPath'])
    assert len(rows)==1636 and sha(BASE)==BASE_SHA and sha(SOURCE)==SOURCE_SHA
    assert any(m['id']==238 for m in read(RUN/'claude-review-evidence.json')['messages'])
    assert not read(RUN/'dedup-audit.json')['matches'] and not read(RUN/'identity-audit.json')['matches']
    save('protected-immediately-before-copy.json',check_protected())
    assert set(map(str,formal_inventory()))=={str(Path(r['path']).resolve()) for r in rows}
    assert Path(rows[i]['path']).resolve()==EXCLUDED.resolve() and rows[i]['split']=='train' and sha(EXCLUDED)==EXCLUDED_SHA
    # Construct and validate the exact permitted diff before copying.
    before=copy.deepcopy(rows[i]);rows[i]['split']=None;rows[i]['excludedReason']=EXCLUDED_REASON;rows[i]['excludedBy']=EXCLUDED_BY
    fields=[k for k in set(before)|set(rows[i]) if before.get(k)!=rows[i].get(k)]
    assert set(fields)=={'split','excludedReason','excludedBy'}
    assert all(rows[j]==old['rows'][j] for j in range(1636) if j!=i)
    assert len(groups(old['rows']))==6 and len(groups(rows))==5
    assert len(groups([r for r in old['rows'] if r.get('split')=='train']))==4
    assert len(groups([r for r in rows if r.get('split')=='train']))==3
    assert GROUP not in {r.get('entityGroup') for r in rows}
    assert not any(READING['fpo']==fpo for fpo in EXISTING_FPOS)
    check_name(destination);assert shutil.disk_usage(DATA).free>2*source.stat().st_size
    with source.open('rb') as s,destination.open('xb') as d:shutil.copyfileobj(s,d)
    assert sha(destination)==sha(source)==SOURCE_SHA
    h,_=fp(destination);assert all(h[k]==row[k] for k in ['sha256','pixelHash','dhash','width','height'])
    receipt={'utc':now(),'id':row['id'],'sourcePath':str(source),'destinationPath':str(destination),
        'sha256':SOURCE_SHA,'entityGroup':GROUP,'split':'train','exclusiveCreate':True,
        'postCopyShaVerified':True,'postCopyPixelAndDhashVerified':True,'copiedWithoutReencoding':True}
    save('copy-receipt-01.json',receipt)
    row.update(path=str(destination),file=destination.relative_to(DATA).as_posix(),relative=destination.relative_to(DATA).as_posix(),
        origin='new',key='new:'+SOURCE_SHA,jointGroup='entity:'+GROUP,admissionStatus='admitted-user-authorized',
        reason='Train replacement for label/S-spec-mismatched oldgroup:7; other baseline rows frozen.')
    rows.append(row);assert len(rows)==1637 and len(groups(rows))==6
    assert len(groups([r for r in rows if r.get('split')=='train']))==4
    diff={'baselinePath':str(BASE),'baselineSha256':BASE_SHA,'oldRows':1636,'newRows':1637,
        'modifiedExistingRows':1,'addedRows':1,'unchangedExistingRows':1635,'changedRowIndexZeroBased':i,
        'changedRowPath':str(EXCLUDED),'changedFields':{
            'split':{'before':'train','after':None},
            'excludedReason':{'beforeFieldPresent':False,'after':EXCLUDED_REASON},
            'excludedBy':{'beforeFieldPresent':False,'after':EXCLUDED_BY}},
        'unchangedOtherFieldsInChangedRow':True,'allOtherRowsExactlyEqual':True,
        'appendedRowIndexZeroBased':1636,'appendedPath':str(destination),'appendedSplit':'train',
        'excludedImageFileUnchanged':True,'frozen016RowAndFileUnchanged':True}
    new={'planOnly':True,'trainingExecuted':False,'baseline':plan['baseline'],
        'summary':{'registeredTotal':1637,'existingRows':1636,'modifiedExistingRows':1,
            'unchangedExistingRows':1635,'newRows':1,'newTrain':1,'disabledTrainRows':1,
            'validationTestHoldoutRowsChanged':0},'rows':rows}
    save('split-plan.json',new);save('copy-ledger.json',[receipt]);save('diff.json',diff)
    save('manifest-topup.json',{'rows':[row],'excludedExistingRow':{'before':before,'after':rows[i]},
        'diff':diff,'trainingExecuted':False,'physicalFilesDeletedOrMoved':False})
    changes={'model':'i3-12100','category':'散片','usableGroupsBefore':6,'usableGroupsAfter':6,
        'trainGroupsBefore':4,'trainGroupsAfter':4,
        'disabledGroups':1,'addedGroups':1,'countsAreNotVerifiedPhysicalCpuCounts':True}
    save('group-count-changes.json',changes)
    actual=formal_inventory();assert len(actual)==1637 and set(map(str,actual))=={str(Path(r['path']).resolve()) for r in rows}
    for r in rows:assert sha(r['path'])==r['sha256']
    written=read(RUN/'split-plan.json')['rows']
    assert [j for j in range(1636) if written[j]!=old['rows'][j]]==[i]
    check=copy.deepcopy(written[i]);assert check.pop('excludedReason')==EXCLUDED_REASON and check.pop('excludedBy')==EXCLUDED_BY
    check['split']='train';assert check==old['rows'][i]
    assert sha(BASE)==BASE_SHA and sha(EXCLUDED)==EXCLUDED_SHA and sha(SOURCE)==SOURCE_SHA
    frozen=read(RUN/'frozen-016-before.json')
    assert written[6]==old['rows'][6]==frozen['row'] and written[6]['split']=='test' and sha(FROZEN)==FROZEN_SHA
    save('frozen-016-after.json',{'rowExactlyEqual':True,'split':'test','path':str(FROZEN),'sha256':sha(FROZEN),'fileUnchanged':True})
    after=check_protected([destination]);save('protected-after.json',after)
    complete={'utc':now(),'newImagePath':str(destination),'newImageSha256':SOURCE_SHA,
        'splitPlan':str(RUN/'split-plan.json'),'splitPlanSha256':sha(RUN/'split-plan.json'),'rows':1637,
        'modifiedExistingRows':1,'addedRows':1,'unchangedExistingRows':1635,'diff':str(RUN/'diff.json'),
        'usableBareGroupsBefore':6,'usableBareGroupsAfter':6,
        'trainBareGroupsBefore':4,'trainBareGroupsAfter':4,'protectedFilesUnchanged':after['filesChecked'],
        'protectedChanged':[],'protectedMissing':[],'protectedUnexpectedAdded':[],
        'excludedPhysicalFilePreserved':True,'oldRunsModelsAndWebsiteUnchanged':True,
        'frozen016RowAndFileUnchanged':True,
        'dedupMatches':0,'trainingExecuted':False,'packagesInstalled':False,'deletedOrMovedFiles':False,'commitOrPushPerformed':False}
    save('admission-complete.json',complete)
    text=['# i3-12100 型號/S-spec不符停用與補圖','',
        f"新圖：`{destination}`",f"SHA-256：`{SOURCE_SHA}`",'',
        f"新 plan：`{RUN/'split-plan.json'}`",f"SHA-256：`{sha(RUN/'split-plan.json')}`",'',
        '總1637列。僅修改既有第7列（zero-based）並追加第1636列；其餘1635列逐列逐欄相同。',
        f"原_017列 split: train → null，新增 excludedReason=`{EXCLUDED_REASON}`、excludedBy=`{EXCLUDED_BY}`；其他欄位不變。",
        '新圖_039.png追加train。散片可用來源組6→6，train4→4。',
        f"Protected {after['filesChecked']}檔 changed=0 / missing=0 / unexpectedAdded=0（授權新複本除外）。",
        '正式及全部待審指紋去重0命中；FPO不重複指定六碼及其他已讀碼。',
        '_016.jpg圖檔與test列完全未變；_017.jpg實體檔案及所有舊圖、既有runs、模型、網站均未變。未刪移、安裝、訓練或commit/push。']
    with (RUN/'admission-report.md').open('x',encoding='utf-8') as f:f.write('\n'.join(text)+'\n')
    print(json.dumps(complete,ensure_ascii=True),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['preflight','execute']);a=parser.parse_args()
    {'preflight':preflight,'execute':execute}[a.phase]()
