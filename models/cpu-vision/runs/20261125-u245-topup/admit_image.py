"""One explicitly authorized crop admission; no training or old-file edits."""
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

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
BASE = ROOT/'models/cpu-vision/runs/20261125-web2-topup/split-plan.json'
BASE_SHA = '48db2369f6c42dac168ddc42730cca2b3882529fc2d95070bd6e3fa93e1efd04'
REVIEW = ROOT/'reports/cpu-user-u245-verify-20261125/codex-review-current.json'
CROP_RECORD = ROOT/'reports/cpu-web-collection-20261125/claude-crop-Ultra-5-245-user-54aab115de.json'
SOURCE = ARCHIVE/'Ultra 5 245/散片/user_20261125_u245_54aab115de_cpu-crop.png'
SOURCE_SHA = '386c9b01a506423ce1e83a706830259f3973b151db51b0518186159b62deb473'
PARENT = ARCHIVE/'Ultra 5 245/散片/user_20261125_u245_54aab115de.webp'
PARENT_SHA = '54aab115de4f0b76bc47f9ce8cfabf9f6ed6759f36106d950a75c543c7ab6218'
GROUP = 'user20261125:Ultra 5 245:V522F643'
PARENT_ID = 'user20261125:Ultra 5 245:54aab115de'
READING = {'model':'Ultra 5 245','sSpec':'SRVFE','fpo':'V522F643'}
BOX = [180,380,830,1130]
EXTENSIONS = {'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
PROTECTED_DIRS = [DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',
                  ROOT/'scripts/cpu_vision',ROOT/'data/cpu-library',ROOT/'reports']
PREVIOUS_SNAPSHOT = ROOT/'reports/cpu-user-u245-verify-20261125/protected-before.json'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def sha(p):
    h = hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()


def save(name,obj):
    with (RUN/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2)
        f.write('\n')


def now():
    return datetime.now(timezone.utc).isoformat()


def fp(p):
    p = Path(p).resolve()
    with Image.open(p) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        gray = np.asarray(im.resize((9,8)).convert('L'))
        dh = sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(p),'sha256':sha(p),
                'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
                'dhash':str(dh),'dhashHex':format(dh,'016x'),'width':im.width,'height':im.height}, np.asarray(im.resize((24,24)),dtype=np.uint8)


def inventory():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def hash_paths(paths):
    paths = sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(map(str,paths),pool.map(sha,paths)))


def protected_paths(exclude=()):
    excluded = {Path(p).resolve() for p in exclude}
    paths = {Path(p).resolve() for p in read(PREVIOUS_SNAPSHOT)}
    for directory in PROTECTED_DIRS:
        if directory.exists():
            paths.update(p.resolve() for p in directory.rglob('*')
                         if p.is_file() and RUN not in p.resolve().parents)
    for p in [ROOT/'.cache/cpu-vision/dataset.json',ROOT/'index.html',ROOT/'package.json',ROOT/'package-lock.json']:
        if p.is_file():
            paths.add(p.resolve())
    return paths-excluded


def verify_protected(before,exclude=()):
    missing = [p for p in before if not Path(p).is_file()]
    actual = hash_paths(p for p in before if Path(p).is_file())
    changed = [p for p in actual if actual[p]!=before[p]]
    added = sorted(map(str,protected_paths(exclude)-{Path(p) for p in before}))
    result = {'utc':now(),'filesChecked':len(before),'changed':changed,'missing':missing,
              'unexpectedAdded':added,'allUnchanged':not (changed or missing or added),
              'newRunExcluded':str(RUN),'allowedNewFormalPaths':[str(p) for p in exclude]}
    assert result['allUnchanged'], 'Protected files changed; stop: '+repr(result)
    return result


def verify_name(destination):
    destination = Path(destination)
    assert destination.parent==DATA/'Ultra 5 245/散片' and destination.parent.is_dir()
    assert destination.suffix==SOURCE.suffix=='.png'
    collisions = [p.name for p in destination.parent.iterdir()
                  if p.name.casefold()==destination.name.casefold() or p.stem.casefold()==destination.stem.casefold()]
    assert not collisions, 'Filename conflict; stop: '+str(destination)+repr(collisions)


def compare(a,b):
    ah,at = a
    bh,bt = b
    distance = (int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae = float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean())
    sh,px = ah['sha256']==bh['sha256'],ah['pixelHash']==bh['pixelHash']
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':sh,'pixelMatch':px,
            'dhashDistance':distance,'mae24Rgb':mae,'matchesThreshold':sh or px or (distance<=8 and mae<18)}


def group_set(rows):
    return {r.get('entityGroup') or r.get('jointGroup') or r['path'] for r in rows
            if r['label']=='Ultra 5 245' and Path(r['path']).parent.name=='散片' and r.get('split') is not None}


def check_inputs():
    assert sha(BASE)==BASE_SHA and len(read(BASE)['rows'])==1572
    record,review = read(CROP_RECORD),read(REVIEW)
    assert record['verdict']==review['verdict']=='pass-derivative'
    assert record['admitOnly']==review['admitOnly']=='crop'
    assert Path(record['path']).resolve()==SOURCE.resolve()==Path(review['path']).resolve()
    assert sha(SOURCE)==record['sha256']==review['sha256']==SOURCE_SHA
    assert sha(PARENT)==record['parentSha256']==review['parentSha256']==PARENT_SHA
    assert sha(CROP_RECORD)==review['claudeCropRecordSha256']
    assert record['reading']==READING and record['cropBoxXYXY']==review['cropBoxXYXY']==BOX
    assert record['entityGroup']==review['entityGroup']==GROUP
    assert review['derivedFrom']==review['mustShareSplitWith']==PARENT_ID
    with Image.open(PARENT) as raw,Image.open(SOURCE) as child_raw:
        region = ImageOps.exif_transpose(raw).convert('RGB').crop(tuple(BOX))
        child = ImageOps.exif_transpose(child_raw).convert('RGB')
        assert child.size==region.size==(650,750) and child.tobytes()==region.tobytes()
    h,_ = fp(SOURCE)
    assert all(h[k]==review['fingerprint'][k] for k in ['sha256','pixelHash','dhash','width','height'])
    return record,review,h


def preflight():
    assert not (RUN/'protected-before.json').exists(), 'Existing preflight; inspect rather than overwrite.'
    record,review,h = check_inputs()
    old = read(BASE)
    paths = inventory()
    registered = {str(Path(r['path']).resolve()):r for r in old['rows']}
    assert len(paths)==len(registered)==1572 and set(map(str,paths))==set(registered)
    directory = DATA/'Ultra 5 245/散片'
    assert directory.is_dir()
    existing = sorted(directory.iterdir())
    pattern = re.compile(re.escape('Ultra 5 245_散片_')+r'(\d+)$')
    nums = [int(m.group(1)) for p in existing if (m:=pattern.fullmatch(p.stem))]
    destination = directory/f'Ultra 5 245_散片_{max(nums,default=0)+1:03d}.png'
    verify_name(destination)
    save('naming-preflight.json',{'directory':str(directory),'existingNames':[p.name for p in existing],
                                'destinationPath':str(destination),'conflicts':[],'exclusiveCreateRequired':True})
    protected = hash_paths(protected_paths())
    save('protected-before.json',protected)
    print(json.dumps({'protectedFilesSnapshotted':len(protected),'formalReferences':1572,'candidates':1}),flush=True)
    references = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(rh,rt) in enumerate(pool.map(fp,paths),1):
            assert registered[rh['path']]['sha256']==rh['sha256'], 'Formal SHA differs from baseline; stop.'
            references.append((rh,rt))
            if i%400==0:
                print(json.dumps({'freshFormalImagesDecoded':i,'total':1572}),flush=True)
    candidate = fp(SOURCE)
    compared = [compare(candidate,reference) for reference in references]
    hits = [r for r in compared if r['matchesThreshold']]
    save('latest-formal-fingerprints.json',[r[0] for r in references])
    save('dedup-audit.json',{'utc':now(),'allReferencesFreshlyDecoded':True,'cacheUsed':False,
        'formalCount':1572,'candidateCount':1,'comparisons':1572,'candidate':candidate[0],
        'threshold':{'sameShaOrExifNormalizedPixelHash':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
        'implementation':'EXIF transpose RGB; pixel SHA256(RGB bytes + str(size)); Pillow default BICUBIC RGB resize9x8 then L; horizontal dHash LSB-first; default BICUBIC RGB resize24x24 MAE.',
        'matches':hits,'unexpectedMatches':hits,
        'nearestFormalByDhash':sorted(compared,key=lambda r:(r['dhashDistance'],r['mae24Rgb']))[:5]})
    assert not hits, 'Duplicate detected; no admission.'
    same_model = [r for r in old['rows'] if r['label']=='Ultra 5 245']
    previous_visual = review['visualReview']['sameModelFormalImagesViewed']
    assert len(same_model)==len(previous_visual)==2
    assert {r['readingFpo'] for r in previous_visual}=={'V448H036','V517H602'}
    assert {str(Path(r['path']).resolve()) for r in previous_visual}=={str(Path(r['path']).resolve()) for r in same_model}
    assert all(registered[str(Path(r['path']).resolve())]['sha256']==r['sha256'] for r in previous_visual)
    identity_hits = [r['path'] for r in old['rows'] if 'V522F643' in json.dumps(
        {k:r.get(k) for k in ['reading','reviewedReading','entityGroup','jointGroup']}).upper()]
    assert not identity_hits and GROUP not in group_set(old['rows'])
    save('identity-audit.json',{'utc':now(),'model':'Ultra 5 245','candidateReading':READING,
        'sameModelFormalImages':previous_visual,'newFpoMatches':identity_hits,'unexpectedMatches':[],
        'visualEvidence':str(REVIEW),'visualEvidenceReusedOnlyAfterFreshShaVerification':True,
        'oldUsableGroups':len(group_set(old['rows'])),'independentUnitVerified':False})
    row = {'id':record['id'],'label':'Ultra 5 245','model':'Ultra 5 245','appearance':'bare','storageCategory':'散片',
        'sourcePath':str(SOURCE),'destinationPath':str(destination),'path':str(destination),
        'file':destination.relative_to(DATA).as_posix(),**{k:v for k,v in h.items() if k!='path'},
        'entityGroup':GROUP,'reading':READING,'verdict':'pass-derivative','claudeVerdict':'pass-derivative',
        'codexVerdict':'pass-derivative','claudeReviewRecord':str(CROP_RECORD),'claudeReviewStatus':'reviewed',
        'codexReviewRecord':str(REVIEW),'claudeConfirmationBridgeMessages':[182,183,185],
        'isDerived':True,'parentIncludedInRun':False,'derivedFrom':PARENT_ID,'mustShareSplitWith':PARENT_ID,
        'parentPath':str(PARENT),'parentSha256':PARENT_SHA,'cropBoxXYXY':BOX,
        'coordinateSpace':'EXIF-normalized original RGB pixels; right/bottom exclusive',
        'cropPixelsEqualOriginalRegion':True,'resized':False,'retouched':False,'kind':'裸片裁切',
        'countsAsIndependentCpu':False,'independentUnitVerified':False,'countsAsNewGroup':True,
        'countsAsNewAppearanceGroup':True,'countsTowardQuota':True,'quotaRole':'first-round',
        'identityGroupingBasis':'Intel model plus readable FPO; parent and crop share one source group',
        'identityLimit':'Usable source groups; not verified independent physical CPU counts.',
        'providedBy':'user','sourceProvidedByUser':True,'sourceUrl':record['sourceUrl'],'page':record['sourceUrl'],
        'sourcePageVerified':False,'imageToPageMatchVerified':False,
        'sourcePageResponseVerified':review.get('sourcePageResponseVerified',False),
        'sourceAccessAudit':review['sourceAccessAudit'],
        'sourceDownloadedOriginalConfirmedByUser':review['sourceDownloadedOriginalConfirmedByUser'],
        'decision':'use','trainable':True,'split':'train',
        'userAuthorizedAdmission':True,'userDecision':'收這一張裁切圖；原圖不入庫',
        'userDecisionEvidence':'Direct current human authorization for one Ultra 5 245 crop; train-only.',
        'trainingExecuted':False,'inferenceExecutedDuringAdmission':False,'reencodedDuringAdmission':False,
        'intendedPurpose':'existing-class-train-topup'}
    save('external-parents.json',[{'id':PARENT_ID,'path':str(PARENT),'sha256':PARENT_SHA,'entityGroup':GROUP,
        'childId':record['id'],'includedInRun':False,'trainable':False,'split':None,
        'requiredSplitIfAdmitted':'train','mustShareSplitWith':record['id'],
        'providedBy':'user','sourceUrl':record['sourceUrl'],'reason':'Watermarked parent retained outside formal data; crop only authorized.'}])
    save('input-records.json',[{'path':str(p),'sha256':sha(p)} for p in [BASE,REVIEW,CROP_RECORD,SOURCE,PARENT]])
    verify_protected(protected)
    verify_name(destination)
    assert inventory()==paths and sha(BASE)==BASE_SHA
    save('admission-plan.json',{'utc':now(),'authority':'Direct current user authorization for exactly this one crop, train-only.',
        'baseline':{'path':str(BASE),'sha256':BASE_SHA,'rows':1572},'rows':[row],
        'excluded':['Watermarked parent 54aab115de','Rejected SRQCS 8bb4e790c1 and its crop 897772510f'],
        'trainingExecuted':False})
    print(json.dumps({'preflight':'pass','fingerprintMatches':0,'unexpectedIdentityMatches':0,
                      'destinationPath':str(destination)},ensure_ascii=True),flush=True)


def admit():
    assert not (RUN/'copy-ledger.json').exists(), 'Existing admission; inspect rather than repeat.'
    record,review,h = check_inputs()
    plan,old = read(RUN/'admission-plan.json'),read(BASE)
    assert len(plan['rows'])==1 and plan['baseline']['sha256']==BASE_SHA
    row = plan['rows'][0]
    assert row['sha256']==SOURCE_SHA and row['entityGroup']==GROUP and row['split']=='train'
    assert not read(RUN/'dedup-audit.json')['unexpectedMatches']
    assert not read(RUN/'identity-audit.json')['unexpectedMatches']
    for item in read(RUN/'input-records.json'):
        assert sha(item['path'])==item['sha256']
    before = read(RUN/'protected-before.json')
    verify_protected(before)
    assert set(map(str,inventory()))=={str(Path(r['path']).resolve()) for r in old['rows']}
    destination = Path(row['destinationPath'])
    verify_name(destination)
    assert shutil.disk_usage(DATA).free>2*SOURCE.stat().st_size
    with SOURCE.open('rb') as src,destination.open('xb') as dest:
        shutil.copyfileobj(src,dest)
    assert sha(destination)==SOURCE_SHA
    copied,_ = fp(destination)
    assert all(copied[k]==h[k]==row[k] for k in ['sha256','pixelHash','dhash','width','height'])
    receipt = {'utc':now(),**{k:row[k] for k in ['id','sourcePath','destinationPath','sha256','entityGroup','split']},
        'exclusiveCreate':True,'postCopyShaVerified':True,'postCopyPixelAndDhashVerified':True,
        'bytesCopiedWithoutReencoding':True,'bytes':destination.stat().st_size}
    save('copy-receipt-01.json',receipt)
    row['admissionStatus'] = 'admitted-user-authorized'
    added = {'origin':'new',**row,'key':'new:'+SOURCE_SHA,'relative':row['file'],'jointGroup':'entity:'+GROUP,
             'reason':'train-only existing-class top-up; frozen1572 prefix unchanged'}
    new = {'planOnly':True,'trainingExecuted':False,'baseline':plan['baseline'],
        'summary':{'oldRows':1572,'newRows':1,'registeredTotal':1573,'newTrain':1,'newValidation':0,
                   'newTest':0,'newHoldout':0,'oldRowsChanged':0,'oldRowsMovedSplit':0,
                   'newEntityGroups':1,'addedBareFiles':1,'addedBoxedFiles':0,'externalParentsNotIncluded':1},
        'rows':copy.deepcopy(old['rows'])+[added]}
    assert new['rows'][:1572]==old['rows'] and len(new['rows'])==1573
    assert added['split']=='train' and not added['countsAsIndependentCpu'] and not added['independentUnitVerified']
    assert added['derivedFrom']==added['mustShareSplitWith']==PARENT_ID and not added['parentIncludedInRun']
    assert {r['split'] for r in new['rows'] if r.get('entityGroup')==GROUP}=={'train'}
    changes = {'model':'Ultra 5 245','category':'散片','appearance':'bare','usableGroupsBefore':len(group_set(old['rows'])),
        'usableGroupsAfter':len(group_set(new['rows'])),'addedFiles':1,'addedGroups':1,
        'countsAreNotVerifiedPhysicalCpuCounts':True}
    assert changes['usableGroupsBefore']==2 and changes['usableGroupsAfter']==3
    save('manifest-topup.json',[row])
    save('split-plan.json',new)
    save('copy-ledger.json',[receipt])
    save('group-count-changes.json',changes)
    actual_inventory = inventory()
    assert len(actual_inventory)==1573 and set(map(str,actual_inventory))=={str(Path(r['path']).resolve()) for r in new['rows']}
    actual_shas = hash_paths(actual_inventory)
    assert all(actual_shas[str(Path(r['path']).resolve())]==r['sha256'] for r in new['rows'])
    assert read(RUN/'split-plan.json')['rows'][:1572]==read(BASE)['rows'] and sha(BASE)==BASE_SHA
    assert sha(SOURCE)==SOURCE_SHA and sha(PARENT)==PARENT_SHA
    assert PARENT_SHA not in {r['sha256'] for r in new['rows']}
    assert not any(r['sha256'].startswith(('8bb4e790c1','897772510f')) for r in new['rows'])
    after = verify_protected(before,[destination])
    save('protected-after.json',after)
    complete = {'utc':now(),'formalCopies':1,'registeredFormalTotal':1573,'prefix1572ExactlyEqual':True,
        'allNewSplits':'train','splitPlan':str(RUN/'split-plan.json'),'splitPlanSha256':sha(RUN/'split-plan.json'),
        'copies':[receipt],'groupCountChanges':changes,'protectedFilesUnchanged':len(before),
        'protectedChanged':[],'protectedMissing':[],'protectedUnexpectedAdded':[],
        'dedupUnexpectedMatches':0,'unexpectedIdentityMatches':0,'pendingParentAndCropUnchanged':True,
        'parentAndRejectedFilesExcluded':True,'oldRunsModelsAndWebsiteUnchanged':True,
        'trainingExecuted':False,'packagesInstalled':False,'filesDeletedOrMoved':False,'commitOrPushPerformed':False}
    save('admission-complete.json',complete)
    print(json.dumps(complete,ensure_ascii=True),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('phase',choices=['preflight','admit'])
    args = parser.parse_args()
    {'preflight':preflight,'admit':admit}[args.phase]()
