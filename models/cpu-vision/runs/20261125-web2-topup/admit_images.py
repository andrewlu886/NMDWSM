"""Admit exactly 17 human-authorized approved images; never train or edit old data."""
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

RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
REVIEW = ROOT/'reports/cpu-web-collection-20261125'
BASE = ROOT/'models/cpu-vision/runs/20261124-web-topup/split-plan.json'
BASE_SHA = '94844730d8c43d2da6058a1d93532aa71d423fb8a50465ca51230feea2bcb49a'
APPROVED = REVIEW/'codex-approved-current-after175.json'
CATEGORIES = {'bare':'散片', 'boxed':'盒裝'}
EXTENSIONS = {'.jpg','.jpeg','.png','.webp','.bmp','.tif','.tiff'}
EXPECTED = {'4656bf5438','c52f3f977f','6f37210268','e3523d81c0','1132dc91e5',
            'a313d4a299','d2f9d538c4','b4e3ad5ffe','da4b85945b','8998236c45',
            '9358f8b0ad','5fe3fba4c0','2263f995f4','269c5c2b7e','7ac4eed430',
            '576f1c11e8','e7a81a54be'}

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def save(name,obj):
    with (RUN/name).open('x',encoding='utf-8') as f:
        json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')

def now():return datetime.now(timezone.utc).isoformat()

def fp(path):
    with Image.open(path) as raw:
        im=ImageOps.exif_transpose(raw).convert('RGB')
        gray=np.asarray(im.resize((9,8)).convert('L'))
        dh=sum(int(b)<<i for i,b in enumerate((gray[:,1:]>gray[:,:-1]).flatten()))
        return {'path':str(path),'sha256':sha(path),
                'pixelHash':hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest(),
                'dhash':str(dh),'dhashHex':format(dh,'016x'),'width':im.width,'height':im.height},np.asarray(im.resize((24,24)),dtype=np.uint8)

def inventory():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))

def hash_paths(paths):
    paths=sorted({Path(p).resolve() for p in paths})
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(map(str,paths),pool.map(sha,paths)))

def verify_protected(before):
    missing=[p for p in before if not Path(p).is_file()]
    actual=hash_paths(p for p in before if Path(p).is_file())
    changes=[p for p in actual if actual[p]!=before[p]]
    assert not missing and not changes, 'Protected files changed; stop: '+repr((missing+changes)[:10])
    return {'utc':now(),'filesChecked':len(before),'changed':changes,'missing':missing,
            'allUnchanged':True,'snapshotSha256':sha(RUN/'protected-before.json')}

def verify_names(rows):
    seen=set()
    for r in rows:
        p=Path(r['destinationPath'])
        assert p.parent==DATA/r['model']/r['storageCategory'] and p.parent.is_dir()
        assert p.suffix==Path(r['sourcePath']).suffix
        assert str(p).casefold() not in seen
        seen.add(str(p).casefold())
        conflicts=[q.name for q in p.parent.iterdir() if q.name.casefold()==p.name.casefold() or q.stem.casefold()==p.stem.casefold()]
        assert not conflicts, 'Filename conflict; stop: '+str(p)+repr(conflicts)

def match(a,b):
    ah,at=a;bh,bt=b
    d=(int(ah['dhash'])^int(bh['dhash'])).bit_count()
    mae=float(np.abs(at.astype(np.int16)-bt.astype(np.int16)).mean()) if d<=8 else None
    sh,px=ah['sha256']==bh['sha256'],ah['pixelHash']==bh['pixelHash']
    return {'path':bh['path'],'sha256':bh['sha256'],'shaMatch':sh,'pixelMatch':px,
            'dhashDistance':d,'mae24Rgb':mae,'matchesThreshold':sh or px or (d<=8 and mae<18)}

def group_key(r):return r.get('entityGroup') or r.get('jointGroup') or r['path']

def group_set(rows,model,category=None,split=None):
    return {group_key(r) for r in rows if r['label']==model and r.get('split') is not None
            and (category is None or Path(r['path']).parent.name==category)
            and (split is None or r['split']==split)}

def reading_of(r):
    rd=copy.deepcopy(r.get('reading') or r.get('readings') or {})
    if r['sha256'].startswith('e7a81a54be'):
        rd={'model':'i9-12900KS','sSpec':'SRLDD','fpo':'X208M159',
            'serial':'U2HM859701621','productCode':'BX8071512900KS'}
    if rd.get('serialNumber') and not rd.get('serial'):rd['serial']=rd['serialNumber']
    rd.setdefault('model',r['model'])
    return rd

def review_record(r):
    if r.get('claudeReviewRecord'):return r['claudeReviewRecord']
    if r['id'].startswith('claude'):
        batch='claude-batch03.json' if r['model'] in ['R5-5600XT','R5-5500X3D'] else ('claude-batch02.json' if r['model'] in ['R7-8700F','R5-4600G'] else 'claude-batch01.json')
        return str(REVIEW/batch)
    return str(RUN/'claude-review-evidence.json')

def identifiers(rd):
    return sorted({str(rd[k]).upper() for k in ['fpo','batch','serial','sn','serialNumber']
                   if rd.get(k) and re.fullmatch(r'[A-Z0-9]{8,20}',str(rd[k]).upper())})

def preflight():
    assert not (RUN/'protected-before.json').exists(), 'Existing preflight; inspect instead of repeating.'
    assert sha(BASE)==BASE_SHA
    old=read(BASE);approved=read(APPROVED)['rows']
    assert len(old['rows'])==1555 and len(approved)==17
    assert {r['sha256'][:10] for r in approved}==EXPECTED
    assert len({r['id'] for r in approved})==17
    assert Counter(r['appearance'] for r in approved)=={'bare':2,'boxed':15}
    assert sum(r['countsAsNewGroup'] for r in approved)==16
    assert sum(r['countsTowardQuota'] for r in approved)==13
    registered={str(Path(r['path']).resolve()):r for r in old['rows']}
    before_inventory=inventory()
    assert len(registered)==1555 and set(registered)==set(map(str,before_inventory))
    expected_old=[r for r in old['rows'] if group_key(r)=='oldgroup:533']
    assert expected_old and all(r['label']=='i9-12900KS' and r['split']=='train' for r in expected_old)
    bridge=read(RUN/'bridge-evidence.json')
    assert any(m['id']==179 and m['sender']=='claude' for m in bridge['messages'])
    evidence={'recordedBy':'codex','evidenceType':'Claude bridge messages and original finder/review JSON; not a newly authored Claude review',
              'directHumanAuthorization':'Current user message authorizes precisely these 17 files, train-only.',
              'bridgeTranscript':str(RUN/'bridge-evidence.json'),'rows':[]}
    names={};rows=[];parents=[]
    for r in approved:
        assert r['verdict'] in ['pass','pass-derivative','pass-same-entity-extra-view']
        source=Path(r['path']).resolve();category=CATEGORIES[r['appearance']]
        assert source.parent==ARCHIVE/r['model']/category and sha(source)==r['sha256']
        h,_=fp(source)
        assert all(h[k]==r['codexFingerprint'][k] for k in ['sha256','pixelHash','dhash','width','height'])
        directory=DATA/r['model']/category
        assert directory.is_dir(), 'Existing category missing; stop.'
        if str(directory) not in names:
            pattern=re.compile(re.escape(r['model']+'_'+category+'_')+r'(\d+)$')
            entries=sorted(directory.iterdir())
            nums=[int(m.group(1)) for p in entries if (m:=pattern.fullmatch(p.stem))]
            names[str(directory)]={'existingNames':[p.name for p in entries],'firstNewNumber':max(nums,default=0)+1,'nextNumber':max(nums,default=0)+1}
        n=names[str(directory)]['nextNumber'];names[str(directory)]['nextNumber']+=1
        destination=directory/f"{r['model']}_{category}_{n:03d}{source.suffix}"
        derived=bool(r.get('derivedFrom'))
        rd=reading_of(r)
        record=review_record(r)
        assert Path(record).is_file() or Path(record)==RUN/'claude-review-evidence.json'
        row={'id':r['id'],'label':r['model'],'model':r['model'],'appearance':r['appearance'],
             'storageCategory':category,'sourcePath':str(source),'destinationPath':str(destination),
             'path':str(destination),'file':destination.relative_to(DATA).as_posix(),
             **{k:v for k,v in h.items() if k!='path'},'reading':rd,'entityGroup':r['entityGroup'],
             'mustShareSplitWith':r.get('mustShareSplitWith'),'quotaRole':r['quotaRole'],'countsTowardQuota':r['countsTowardQuota'],
             'countsAsNewGroup':r['countsAsNewGroup'],'countsAsNewAppearanceGroup':r['countsAsNewGroup'],
             'independentUnitVerified':False,'countsAsIndependentCpu':False if derived or not r['countsAsNewGroup'] or r.get('catalogRender') else None,
             'sourceUrl':r['sourceUrl'],'imageUrl':r.get('imageUrl'),'page':r['sourceUrl'],
             'sourceDownloadedOriginalConfirmedByUser':False,
             'imageToPageMatchVerified':r.get('imageToPageMatchVerified',False),
             'sourcePageVerified':r.get('sourcePageVerified',r.get('sourcePageAccessVerified',r.get('imageToPageMatchVerified',False))),
             'verdict':r['verdict'],'claudeVerdict':r['verdict'],'codexVerdict':r['codexVerdict'],
             'claudeReviewRecord':record,'claudeReviewEvidence':str(RUN/'claude-review-evidence.json'),
             'claudeReviewStatus':'reviewed','reviewedApprovedManifest':str(APPROVED),
             'isDerived':derived,'parentIncludedInRun':False,'decision':'use','trainable':True,'split':'train',
             'userAuthorizedAdmission':True,'trainingExecuted':False,'inferenceExecutedDuringAdmission':False,
             'reencodedDuringAdmission':False,'intendedPurpose':'existing-class-train-topup',
             'identityLimit':'Source/appearance groups; not verified independent physical CPU counts.',
             'identityGroupingBasis':r.get('groupingBasis') or r.get('groupingNote') or 'Intel model+FPO/box serial; AMD full serial; otherwise approved source-photo group',
             'kind':'裸片實拍' if r['appearance']=='bare' else '盒裝實拍'}
        for key in ['userDecision','userDecisionEvidence','catalogRender','imageNature','sourcePageEvidence','sourceAccessAudit','qualityNotes']:
            if key in r:row[key]=copy.deepcopy(r[key])
        if row['sourcePageVerified'] is False and not row.get('userDecision'):
            row.update({'userDecision':'本次明確授權此17檔正式入庫',
                        'userDecisionEvidence':'Direct current human request authorizes the entire 17-file allowlist; no retrospective source verification claimed.'})
        if r['sha256'][:10] in {'4656bf5438','c52f3f977f'}:
            row.update({'userDecision':'收兩張','userDecisionEvidence':'AI Bridge main165; directly referenced in current user authorization'})
        if r.get('catalogRender'):
            row.update({'catalogRender':True,'kind':'盒裝官方渲染圖','userDecision':'收',
                        'labelTrust':'user-accepted-official-render','countsAsIndependentCpu':False})
        if r['sha256'].startswith('e7a81a54be'):
            row.update({'entityGroup':'oldgroup:533','mustShareSplitWith':'oldgroup:533',
                        'countsAsNewGroup':False,'countsAsNewAppearanceGroup':False,'countsAsIndependentCpu':False,
                        'expectedSameEntityAs':[x['path'] for x in expected_old],
                        'identityGroupingBasis':'Expected same CPU/box identity: FPO X208M159 and box SN U2HM859701621; user accepts extra view'})
        if derived:
            assert r['sha256'].startswith('d2f9d538c4') and source.suffix=='.png' and source.stem.endswith('_label-crop')
            crop=r['crop'];parent=next(x for x in read(REVIEW/'claude-batch02.json')['rows'] if x['model']=='R5-4600G')
            assert sha(parent['path'])==parent['sha256']
            original_im=ImageOps.exif_transpose(Image.open(parent['path'])).convert('RGB')
            crop_im=ImageOps.exif_transpose(Image.open(source)).convert('RGB')
            region=original_im.crop(tuple(crop['cropBoxXYXY']))
            assert region.size==crop_im.size==(710,340) and region.tobytes()==crop_im.tobytes()
            row.update({'derivedFrom':r['derivedFrom'],'mustShareSplitWith':r['mustShareSplitWith'],
                        'parentPath':parent['path'],'parentSha256':parent['sha256'],'cropBoxXYXY':crop['cropBoxXYXY'],
                        'cropPixelsEqualOriginalRegion':True,'resized':False,'retouched':False,'kind':'盒裝標籤裁切'})
            parents.append({'id':r['derivedFrom'],'path':parent['path'],'sha256':parent['sha256'],
                            'entityGroup':r['entityGroup'],'childId':r['id'],'includedInRun':False,'trainable':False,'split':None,
                            'mustShareSplitWith':r['entityGroup'],'requiredSplitIfAdmitted':'train'})
        evidence['rows'].append({'id':r['id'],'sha256':r['sha256'],'verdict':row['verdict'],
                                 'sourceRecord':record if Path(record)!=RUN/'claude-review-evidence.json' else None,
                                 'claudeConfirmationBridge':179,'userDecision':row.get('userDecision'),
                                 'note':'Current human authorization and Claude confirmation resolve historical pending/uncertain statuses only for this allowlist.'})
        rows.append(row)
    assert len(parents)==1 and len({r['entityGroup'] for r in rows})==17
    assert not {'8bb4e790c1','897772510f','cbafb20c5b'} & {r['sha256'][:10] for r in rows}
    verify_names(rows)
    save('naming-preflight.json',names)
    save('claude-review-evidence.json',evidence)
    save('external-parents.json',parents)
    protected_paths={Path(p) for p in read(REVIEW/'codex-protected-before-review173-175.json')}
    directories=[DATA,ARCHIVE,ROOT/'models/cpu-vision',ROOT/'public',ROOT/'src',ROOT/'scripts/cpu_vision',ROOT/'data/cpu-library',ROOT/'reports']
    for directory in directories:
        if directory.exists():
            protected_paths.update(p.resolve() for p in directory.rglob('*') if p.is_file() and RUN not in p.resolve().parents)
    for p in [ROOT/'.cache/cpu-vision/dataset.json',ROOT/'index.html',ROOT/'package.json',ROOT/'package-lock.json']:
        if p.is_file():protected_paths.add(p)
    protected=hash_paths(protected_paths)
    save('protected-before.json',protected)
    print(json.dumps({'protectedFilesSnapshotted':len(protected),'candidates':17}),flush=True)
    refs=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for i,(h,t) in enumerate(pool.map(fp,before_inventory),1):
            assert registered[h['path']]['sha256']==h['sha256'], 'Formal image SHA differs from baseline; stop.'
            refs.append((h,t))
            if i%300==0:print(json.dumps({'freshFormalImagesDecoded':i,'total':1555}),flush=True)
    fresh=[fp(r['sourcePath']) for r in rows]
    comparisons=[];hits=[]
    for i,r in enumerate(rows):
        formal=[match(fresh[i],ref) for ref in refs]
        batch=[match(fresh[i],other) for n,other in enumerate(fresh) if n!=i]
        matches=[{'scope':scope,**v} for scope,vs in [('formal',formal),('batch',batch)] for v in vs if v['matchesThreshold']]
        hits.extend({'id':r['id'],**v} for v in matches)
        comparisons.append({'id':r['id'],'formalPairsChecked':1555,'batchPairsChecked':16,'matches':matches,
                            'nearestFormalByDhash':sorted(formal,key=lambda v:v['dhashDistance'])[:5]})
    save('latest-formal-fingerprints.json',[h for h,_ in refs])
    save('dedup-audit.json',{'utc':now(),'allReferencesFreshlyDecoded':True,'cacheUsed':False,
        'formalCount':1555,'candidateCount':17,'formalComparisons':1555*17,'directedBatchComparisons':17*16,'uniqueBatchPairs':136,
        'threshold':{'sameShaOrNormalizedPixelHash':True,'dhashMax':8,'mae24RgbStrictlyLessThan':18},
        'matches':hits,'unexpectedMatches':hits,'comparisons':comparisons})
    assert not hits, 'Fingerprint duplicate; stop without any formal copies.'

    index=read(ROOT/'reports/cpu-web-collection-20261124/formal-identity-index.json')
    assert len(index)==1531 and all(registered[str(Path(x['path']).resolve())]['sha256']==x['sha256'] for x in index)
    known=read(REVIEW/'codex-review-claude-batch01-v002.json')['legacyKnownIdentifiers']
    known['i9-12900KS']=['X207N484','V204I694','X208M159','V204H487','V204F559']
    identity_rows=[];unexpected=[];expected_hits=[]
    for i,r in enumerate(rows):
        same_model=[x for x in old['rows'] if x['label']==r['model']]
        tokens=identifiers(r['reading'])
        texts=[json.dumps({k:x.get(k) for k in ['entityGroup','jointGroup','reading','reviewedReading']}).upper() for x in same_model]
        texts+=[x.get('ocrText','').upper() for x in index if x['model']==r['model']]
        texts+=known.get(r['model'],[])
        found=[token for token in tokens if any(token in re.sub(r'[^A-Z0-9]','',text) for text in texts)]
        expected=r['sha256'].startswith('e7a81a54be')
        batch_found=[{'id':other['id'],'tokens':sorted(set(tokens)&set(identifiers(other['reading'])))}
                     for n,other in enumerate(rows) if n!=i and r['model']==other['model'] and set(tokens)&set(identifiers(other['reading']))]
        if expected:
            assert 'X208M159' in found and r['entityGroup']=='oldgroup:533' and r['split']=='train'
            expected_hits.append({'id':r['id'],'identifiers':found,'expectedGroup':'oldgroup:533','oldPaths':r['expectedSameEntityAs']})
        elif found or batch_found:unexpected.append({'id':r['id'],'formalIdentifiers':found,'batchMatches':batch_found})
        identity_rows.append({'id':r['id'],'identifiersCompared':tokens,'sameModelFormalImages':len(same_model),
                              'knownLegacyVisualReadings':known.get(r['model'],[]),'formalMatches':found,'batchMatches':batch_found,
                              'expectedSameEntity':expected,'reviewRecord':r['claudeReviewRecord'],
                              'visualReviewReuse':'Prior independent same-model visual reviews retained; all referenced formal bytes freshly verified.',
                              'noReadableIdentifier':not bool(tokens)})
    save('identity-audit.json',{'utc':now(),'rows':identity_rows,'expectedSameEntityMatches':expected_hits,
        'unexpectedMatches':unexpected,'all1555FormalShasVerified':True,'legacyOcrIndexRows':1531,
        'limitation':'Some legacy pictures and approved box fronts have no readable serial/FPO; source-photo grouping is user-authorized, physical independence remains unverified.'})
    assert not unexpected and len(expected_hits)==1, 'Unexpected identity match; stop without copies.'
    verify_protected(protected)
    assert inventory()==before_inventory and sha(BASE)==BASE_SHA
    verify_names(rows)
    save('input-records.json',[{'path':str(p),'sha256':sha(p)} for p in [APPROVED,BASE,RUN/'bridge-evidence.json']])
    save('admission-plan.json',{'utc':now(),'authority':'Direct current user authorization for exactly 17 approved files, train-only.',
        'approvedList':str(APPROVED),'approvedListSha256':sha(APPROVED),
        'baseline':{'path':str(BASE),'sha256':BASE_SHA,'rows':1555},'rows':rows,
        'copyMethod':'exclusive-create byte copy; preserve source extension','trainingExecuted':False})
    print(json.dumps({'preflight':'pass','candidates':17,'fingerprintMatches':0,'expectedSameEntity':1,'unexpectedIdentityMatches':0}),flush=True)

def counts(old,new,rows):
    changes=[]
    for model in sorted({r['model'] for r in rows}):
        for appearance,category in CATEGORIES.items():
            b,a=group_set(old,model,category),group_set(new,model,category)
            tb,ta=group_set(old,model,category,'train'),group_set(new,model,category,'train')
            changes.append({'model':model,'appearance':appearance,'category':category,
                'usableGroupsBefore':len(b),'usableGroupsAfter':len(a),'addedCategoryGroups':len(a-b),
                'addedFiles':sum(r['model']==model and r['appearance']==appearance for r in rows),
                'trainGroupsBefore':len(tb),'trainGroupsAfter':len(ta),
                'newEntityGroupsGlobally':len({r['entityGroup'] for r in rows if r['model']==model and r['appearance']==appearance}-group_set(old,model)),
                'countsAreNotVerifiedPhysicalCpuCounts':True})
    return changes

def admit():
    assert not (RUN/'copy-ledger.json').exists(), 'Existing admission; inspect instead of repeating.'
    plan=read(RUN/'admission-plan.json');old=read(BASE);rows=plan['rows']
    assert len(old['rows'])==1555 and sha(BASE)==BASE_SHA and len(rows)==17
    assert sha(APPROVED)==plan['approvedListSha256']
    assert not read(RUN/'dedup-audit.json')['unexpectedMatches']
    assert not read(RUN/'identity-audit.json')['unexpectedMatches']
    before=read(RUN/'protected-before.json')
    verify_protected(before)
    assert set(map(str,inventory()))=={str(Path(r['path']).resolve()) for r in old['rows']}
    verify_names(rows)
    assert all(sha(r['sourcePath'])==r['sha256'] for r in rows)
    assert shutil.disk_usage(DATA).free>2*sum(Path(r['sourcePath']).stat().st_size for r in rows)
    ledger=[]
    for i,r in enumerate(rows,1):
        with Path(r['sourcePath']).open('rb') as src,Path(r['destinationPath']).open('xb') as dest:
            shutil.copyfileobj(src,dest)
        assert sha(r['destinationPath'])==r['sha256']
        h,_=fp(r['destinationPath'])
        assert all(h[k]==r[k] for k in ['sha256','pixelHash','dhash','width','height'])
        receipt={'utc':now(),**{k:r[k] for k in ['id','model','appearance','sourcePath','destinationPath','sha256','entityGroup','split']},
            'exclusiveCreate':True,'postCopyShaVerified':True,'postCopyPixelAndDhashVerified':True,'bytesCopiedWithoutReencoding':True}
        save(f'copy-receipt-{i:02d}.json',receipt);ledger.append(receipt)
    manifest=copy.deepcopy(rows)
    for r in manifest:r['admissionStatus']='admitted-user-authorized'
    added=[{'origin':'new',**r,'key':'new:'+r['sha256'],'relative':r['file'],
            'jointGroup':r['entityGroup'] if r['entityGroup']=='oldgroup:533' else 'entity:'+r['entityGroup'],
            'reason':'train-only existing-class top-up; frozen1555 prefix unchanged'} for r in manifest]
    new={'planOnly':True,'trainingExecuted':False,'baseline':plan['baseline'],
         'summary':{'oldRows':1555,'newRows':17,'registeredTotal':1572,'newTrain':17,'newValidation':0,'newTest':0,'newHoldout':0,
                    'oldRowsChanged':0,'oldRowsMovedSplit':0,'newEntityGroups':16,'sameExistingEntityExtraViews':1,
                    'addedBareFiles':2,'addedBoxedFiles':15,'quotaGroups':13,'extraApprovedGroups':3,'externalParentsNotIncluded':1},
         'rows':copy.deepcopy(old['rows'])+added}
    assert new['rows'][:1555]==old['rows'] and len(new['rows'])==1572
    assert all(r['split']=='train' and not r['independentUnitVerified'] and not r['trainingExecuted'] for r in added)
    assert len({r['entityGroup'] for r in added}- {group_key(r) for r in old['rows']})==16
    extra=next(r for r in added if r['sha256'].startswith('e7a81a54be'))
    assert extra['entityGroup']==extra['mustShareSplitWith']==extra['jointGroup']=='oldgroup:533'
    assert not extra['countsAsNewGroup']
    assert {r['split'] for r in new['rows'] if group_key(r)=='oldgroup:533'}=={'train'}
    changes=counts(old['rows'],new['rows'],rows)
    save('manifest-topup.json',manifest)
    save('split-plan.json',new)
    save('copy-ledger.json',ledger)
    save('group-count-changes.json',{'countingRule':'split!=null; category=parent folder; distinct entityGroup else jointGroup else path',
        'countsAreNotVerifiedPhysicalCpuCounts':True,
        'note':'12900KS category gains two usable box groups, but one is an existing global entity extra view; globally only one new 12900KS entity.',
        'rows':changes})
    actual_inventory=inventory()
    assert len(actual_inventory)==1572 and set(map(str,actual_inventory))=={str(Path(r['path']).resolve()) for r in new['rows']}
    assert all(sha(r['path'])==r['sha256'] for r in new['rows'])
    assert read(RUN/'split-plan.json')['rows'][:1555]==read(BASE)['rows']
    assert sha(BASE)==BASE_SHA
    after=verify_protected(before);save('protected-after.json',after)
    assert all(sha(r['sourcePath'])==r['sha256'] for r in rows)
    parents=read(RUN/'external-parents.json')
    assert all(sha(p['path'])==p['sha256'] and p['sha256'] not in {r['sha256'] for r in added} for p in parents)
    complete={'utc':now(),'formalCopies':17,'originals':16,'derivatives':1,'registeredFormalTotal':1572,
        'prefix1555ExactlyEqual':True,'allNewSplits':'train','newEntityGroups':16,'sameExistingEntityExtraViews':1,
        'protectedFilesUnchanged':len(before),'protectedChanged':[],'dedupUnexpectedMatches':0,'expectedSameEntityMatches':1,
        'allIndependentUnitVerifiedFalse':True,'trainingExecuted':False,'inferenceExecutedDuringAdmission':False,
        'packagesInstalled':False,'commitOrPushPerformed':False,'filesDeletedOrMoved':False,
        'pendingOriginalsUnchanged':True,'oldRunsModelsAndWebsiteUnchanged':True,
        'splitPlan':str(RUN/'split-plan.json'),'splitPlanSha256':sha(RUN/'split-plan.json'),
        'approvedList':str(APPROVED),'approvedListSha256':sha(APPROVED),'copies':ledger,'groupCountChanges':changes}
    save('admission-complete.json',complete)
    lines=['# 網路補圖第二批入庫結果','',
        '17檔原樣複製，全部train；16個新追溯組＋1張既有CPU額外視角。未訓練。',
        '正式plan為1572列；前1555列逐列逐欄與基底完全相同。',
        '新plan SHA-256：`'+complete['splitPlanSha256']+'`','',
        '| 型號 | 散片可用組數 | 盒裝可用組數 |','|---|---:|---:|']
    for model in sorted({r['model'] for r in rows}):
        parts=[c for c in changes if c['model']==model]
        b=next(c for c in parts if c['appearance']=='bare');x=next(c for c in parts if c['appearance']=='boxed')
        lines.append(f"| {model} | {b['usableGroupsBefore']} → {b['usableGroupsAfter']} | {x['usableGroupsBefore']} → {x['usableGroupsAfter']} |")
    lines+=['','12900KS盒裝0→2包含oldgroup:533既有CPU的額外視角；全庫只新增1個12900KS追溯組，不宣稱新增兩顆CPU。',
        '', '| 新路徑 | SHA-256 |','|---|---|']
    for r in ledger:
        link=r['destinationPath'].replace('\\','/')
        lines.append('| ['+Path(r['destinationPath']).name+'](<'+link+'>) | `'+r['sha256']+'` |')
    lines+=['',f"受保護檔案{len(before)}個：SHA變動0、遺失0。正式1555張及批內指紋重算：0重複；預期身分對應1筆（e7a→oldgroup:533）。",
        '來源例外保留sourcePageVerified=false與userDecision；250KF Plus保留catalogRender=true。R5-4600G僅收裁切；245原圖與裁切均未入庫。',
        '未改舊圖、舊run、舊split、模型、網站、待審原檔；未刪檔、安裝、訓練或commit/push。']
    with (RUN/'admission-report.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps({k:v for k,v in complete.items() if k not in ['copies','groupCountChanges']},ensure_ascii=True),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['preflight','admit'])
    args=parser.parse_args();{'preflight':preflight,'admit':admit}[args.phase]()
