"""Verify user-supplied 245 and Claude crop; no admission or image modifications."""
import concurrent.futures
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[1]
DATA=Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE=Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
CROP_RECORD=ROOT/'reports/cpu-web-collection-20261125/claude-crop-Ultra-5-245-user-54aab115de.json'
PLAN=ROOT/'models/cpu-vision/runs/20261125-web2-topup/split-plan.json'
PLAN_SHA='48db2369f6c42dac168ddc42730cca2b3882529fc2d95070bd6e3fa93e1efd04'
EXTS={'.jpg','.jpeg','.png','.webp','.tif','.tiff','.bmp'}

def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()
def save(name,obj):
    with (OUT/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def hash_paths(paths):
    paths=sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(map(str,paths),pool.map(sha,paths)))
def fp(p):
    with Image.open(p) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB')
        gray=np.asarray(im.resize((9,8)).convert('L'))
        dh=sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(p),'sha256':sha(p),'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
                'dhash':str(dh),'dhashHex':format(dh,'016x'),'width':im.width,'height':im.height},np.asarray(im.resize((24,24)),dtype=np.uint8)
def compare(a,b):
    ah,at=a;bh,bt=b
    distance=(int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae=float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean())
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':ah['sha256']==bh['sha256'],
            'pixelMatch':ah['pixelHash']==bh['pixelHash'],'dhashDistance':distance,'mae24Rgb':mae,
            'matchesThreshold':ah['sha256']==bh['sha256'] or ah['pixelHash']==bh['pixelHash'] or (distance<=8 and mae<18)}

assert sha(PLAN)==PLAN_SHA
plan=read(PLAN);assert len(plan['rows'])==1572
record=read(CROP_RECORD)
parent_path,child_path=Path(record['parentPath']).resolve(),Path(record['path']).resolve()
assert sha(parent_path)==record['parentSha256']=='54aab115de4f0b76bc47f9ce8cfabf9f6ed6759f36106d950a75c543c7ab6218'
assert sha(child_path)==record['sha256']=='386c9b01a506423ce1e83a706830259f3973b151db51b0518186159b62deb473'
assert record['cropBoxXYXY']==[180,380,830,1130]
parent_im=ImageOps.exif_transpose(Image.open(parent_path)).convert('RGB')
child_im=ImageOps.exif_transpose(Image.open(child_path)).convert('RGB')
region=parent_im.crop(tuple(record['cropBoxXYXY']))
assert child_im.size==region.size==(650,750) and child_im.tobytes()==region.tobytes()
formal_paths=[Path(r['path']).resolve() for r in plan['rows']]
disk_paths=sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTS and not p.relative_to(DATA).parts[0].startswith('_'))
assert set(formal_paths)==set(disk_paths) and len(disk_paths)==1572
pending_all=sorted(p.resolve() for p in ARCHIVE.rglob('*') if p.is_file() and p.suffix.lower() in EXTS)
pending=[p for p in pending_all if p not in {parent_path,child_path}]
assert parent_path in pending_all and child_path in pending_all

protected={Path(p) for p in read(ROOT/'models/cpu-vision/runs/20261125-web2-topup/protected-before.json')}
for directory in [DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',ROOT/'scripts/cpu_vision',ROOT/'data/cpu-library',ROOT/'reports']:
    if directory.exists():protected.update(p.resolve() for p in directory.rglob('*') if p.is_file() and OUT not in p.resolve().parents)
before=hash_paths(protected);save('protected-before.json',before)
print(json.dumps({'formalReferences':len(formal_paths),'otherPendingReferences':len(pending),'pendingIncludingParentAndCrop':len(pending_all),'protectedFiles':len(before)}),flush=True)
paths=formal_paths+pending
scope=['formal']*len(formal_paths)+['pending']*len(pending)
registered={str(Path(r['path']).resolve()):r['sha256'] for r in plan['rows']}
references=[]
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
    for i,item in enumerate(pool.map(fp,paths),1):
        if scope[i-1]=='formal':assert registered[item[0]['path']]==item[0]['sha256']
        references.append(item)
        if i%400==0:print(json.dumps({'freshReferencesDecoded':i,'total':len(paths)}),flush=True)
save('reference-fingerprints.json',[{'scope':s,**r[0]} for r,s in zip(references,scope)])
candidates=[fp(parent_path),fp(child_path)]
audits=[]
for candidate in candidates:
    compared=[{'scope':s,**compare(candidate,reference)} for reference,s in zip(references,scope)]
    hits=[r for r in compared if r['matchesThreshold']]
    audits.append({'fingerprint':candidate[0],'formalComparisons':1572,'pendingComparisons':len(pending),
                   'matches':hits,'nearestByDhash':sorted(compared,key=lambda r:(r['dhashDistance'],r['mae24Rgb']))[:5]})
    assert not hits, 'Unexpected duplicate; keep pending and report.'
mutual=compare(candidates[0],candidates[1])
same_model=[r for r in plan['rows'] if r['label']=='Ultra 5 245']
assert len(same_model)==2
known=['V448H036','V517H602']
assert record['reading']=={'model':'Ultra 5 245','sSpec':'SRVFE','fpo':'V522F643'}
formal_text_matches=[r['path'] for r in plan['rows'] if 'V522F643' in json.dumps({k:r.get(k) for k in ['reading','entityGroup','jointGroup']})]
assert not formal_text_matches and 'V522F643' not in known
other_same_model=[str(p) for p in pending if 'Ultra 5 245' in p.parts]

missing=[p for p in before if not Path(p).is_file()]
actual=hash_paths(p for p in before if Path(p).is_file())
changed=[p for p in actual if before[p]!=actual[p]]
assert not missing and not changed and sha(PLAN)==PLAN_SHA
assert read(PLAN)['rows']==plan['rows'] and disk_paths==sorted(formal_paths)
after={'filesChecked':len(before),'changed':changed,'missing':missing,'allUnchanged':True,
       'formalRows':1572,'planSha256':sha(PLAN)}
save('protected-after.json',after)
dedup={'allReferencesFreshlyDecoded':True,'cacheUsed':False,'formalCount':1572,'otherPendingCount':len(pending),
       'pendingIncludingCandidates':len(pending_all),'referencesPerCandidate':len(paths),'candidates':audits,
       'threshold':{'shaOrExifNormalizedPixelEqual':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
       'parentCropComparison':{'relationship':'expected parent/derivative; never count twice',**mutual}}
save('dedup-audit.json',dedup)
review={'reviewer':'codex','date':datetime.now(timezone.utc).isoformat(),'bridgeRead':[182,183],
        'claudeCropRecord':str(CROP_RECORD),'claudeCropRecordSha256':sha(CROP_RECORD),
        'verdict':'pass-derivative','admitOnly':'crop','parentVerdict':'parent-only-watermark',
        'parentPath':str(parent_path),'parentSha256':record['parentSha256'],'path':str(child_path),'sha256':record['sha256'],
        'parentFingerprint':candidates[0][0],'fingerprint':candidates[1][0],
        'reading':{'model':'INTEL CORE ULTRA 5 / 245','sSpec':'SRVFE','fpo':'V522F643'},
        'visualReview':{'parentAndCropViewedAtOriginalResolution':True,'fullCpuRetained':True,'allFourMarkingLinesReadable':True,
                        'watermarkOutsideCrop':True,'watermarkLocation':'bottom right of parent, below the crop bottom edge',
                        'sameModelFormalImagesViewed':[{'path':r['path'],'sha256':r['sha256'],'readingFpo':f} for r,f in zip(same_model,['V517H602','V448H036'])]},
        'officialSpecCheck':{'url':'https://www.intel.com/content/www/us/en/products/sku/241876/intel-core-ultra-5-processor-245-24m-cache-up-to-5-10-ghz/ordering.html',
                             'publisher':'Intel','result':'SRVFE listed for Ultra 5 245; matches observed image, unlike prior rejected SRQCS candidate.'},
        'cropBoxXYXY':record['cropBoxXYXY'],'coordinateSpace':'EXIF-normalized RGB; right/bottom exclusive',
        'size':[650,750],'pixelEqualityVerified':True,'resized':False,'retouched':False,'reencodedParent':False,
        'derivedFrom':'user20261125:Ultra 5 245:54aab115de',
        'mustShareSplitWith':'user20261125:Ultra 5 245:54aab115de',
        'entityGroup':'user20261125:Ultra 5 245:V522F643','countsAsIndependentCpu':False,'independentUnitVerified':False,
        'countsAsNewAppearanceGroup':True,'appearanceGroupLimit':'Parent and crop together count as one traced group; physical independence not independently proven.',
        'identityAudit':{'knownSameModelFormalFpos':known,'matches':formal_text_matches,'otherSameModelPendingImages':other_same_model,
                         'priorRejectedCandidate':'V435I443 / SRQCS remains rejected and untouched'},
        'sourceUrl':record['sourceUrl'],'sourceProvidedByUser':True,'sourceDownloadedOriginalConfirmedByUser':False,
        'sourcePageVerified':False,'imageToPageMatchVerified':False,
        'sourcePageStatus':'Public webpage tool returned567; direct source check is recorded separately. No unverified page correspondence claimed.',
        'sourceAccessAudit':str(OUT/'source-access.json'),
        'formalReferences':1572,'otherPendingReferences':len(pending),'unexpectedFingerprintMatches':0,
        'protectedFilesUnchanged':len(before),'trainingExecuted':False,'admissionExecuted':False,'trainable':False,'split':None,
        'formalTotalUnchanged':1572,'formalPlan':str(PLAN),'formalPlanSha256':PLAN_SHA,
        'scope':'Pending-only independent review. Does not authorize admission.'}
save('codex-review.json',review)
print(json.dumps({'verdict':'pass-derivative','sha256':record['sha256'],'pixelEquality':True,'formal':1572,'otherPending':len(pending),
                  'matches':0,'protectedChanged':0,'admissionExecuted':False,'trainingExecuted':False},ensure_ascii=True),flush=True)
