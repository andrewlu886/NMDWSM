"""Final identity audit and byte-preserving admission of the cross-checked 60 files."""
import argparse
import copy
import json
import re
import shutil
import sys
from collections import Counter
from pathlib import Path

RUN=Path(__file__).resolve().parent
ROOT=RUN.parents[3]
sys.path.insert(0,str(ROOT/'reports/cpu-web-boxed-round2-20261125'))
from admit_round2 import (OUT,DATA,ARCHIVE,PLAN,PLAN_SHA,FINAL,FORBIDDEN,read,save,sha,fp,
    now,inventory,protected_check,verify_name,groups,model)

def tokens(value):
    text=json.dumps(value,ensure_ascii=True).upper()
    # Intel FPO and AMD/Intel serial shapes only, excluding model/OPN/lot codes.
    return set(re.findall(r'(?<![A-Z0-9])(?:[LXVB]\d{3}[A-Z]\d{3}|9[A-Z0-9]{11}|[A-Z0-9]{4}\d{9})(?![A-Z0-9])',text))

def identity():
    final=read(FINAL);old=read(PLAN)['rows'];fresh={x['path']:x for x in read(RUN/'latest-formal-fingerprints.json')}
    assert len(old)==1573 and sha(PLAN)==PLAN_SHA
    legacy={};evidence=[]
    for p in sorted(OUT.glob('legacy-*-index*.json')):
        for r in read(p):
            if isinstance(r,dict) and r.get('path'):
                path=str(Path(r['path']).resolve())
                if path not in fresh: continue  # Some visual indexes also contain pending/supporting views.
                assert fresh[path]['sha256']==r['sha256']
                legacy[path]=r
        evidence.append({'path':str(p),'sha256':sha(p)})
    ocr=read(ROOT/'.cache/cpu-vision/ocr.json')
    structured=[]
    for r in old:
        reading={k:r[k] for k in ['reading','reviewedReading','entityGroup','jointGroup'] if k in r}
        cached=ocr.get(r['sha256'],[])
        structured.append({'model':model(r),'path':r['path'],'sha256':r['sha256'],
            'readingMetadata':reading,'cachedOcrTokensUnverified':tokens(cached),
            'tokens':tokens(reading)|tokens(cached),'priorVisualIndexCovered':r['path'] in legacy})
    source=read(OUT/'approved-pending-v002.json')['rows']+read(OUT/'batch10.json')['rows']
    source_map={r['sha256']:r for r in source}
    matches=[];results=[]
    for r in final['rows']:
        raw=source_map.get(r['sha256'],{})
        reading={'reviewedReading':r['reading'],'supportingReading':raw.get('readingBeforeReconciliation',{})}
        tt=tokens(reading)
        same=[x for x in structured if x['model']==r['model']]
        hits=[{'path':x['path'],'sha256':x['sha256'],'sharedTokens':sorted(tt&x['tokens'])}
            for x in same if tt&x['tokens']]
        matches.extend([{'candidate':r['sourcePath'],'model':r['model'],**x} for x in hits])
        results.append({'id':r['id'],'model':r['model'],'reading':reading,'identityTokensCompared':sorted(tt),
            'entityGroup':r['entityGroup'],'sameModelFormalCount':len(same),
            'sameModelFormalReferences':[{'path':x['path'],'sha256':x['sha256'],
                'identityTokens':sorted(x['tokens']),'priorVisualIndexCovered':x['priorVisualIndexCovered']} for x in same],
            'matches':hits,'physicalUnitIndependenceVerified':False})
    pairs=[]
    for i,r in enumerate(results):
        for other in results[:i]:
            overlap=set(r['identityTokensCompared'])&set(other['identityTokensCompared'])
            if r['model']==other['model'] and overlap:
                pairs.append({'id':r['id'],'otherId':other['id'],'sharedTokens':sorted(overlap)})
    prior=[]
    for name in ['batch02-v002.json','batch03-v002.json','batch04.json','batch05.json','batch06.json',
                 'batch07.json','batch08.json','batch09.json','batch10.json']:
        a=read(OUT/name)
        prior.append({'path':str(OUT/name),'sha256':sha(OUT/name),
            'sameModelVisualEvidence':a.get('identityAudit',a.get('sameModelIdentityReview',{}))})
    r34100=[{'path':r['path'],'sha256':r['sha256']} for r in old if model(r)=='R3-4100']
    direct={'model':'R3-4100','imagesViewedThisAdmission':r34100,
        'readableOldSerials':['9LG1268020058','9LJ6050020358'],
        'additionalOldSerialReadingsUncertain':['bare002/003 approximately 9KL4767Q20164','bare006 approximately 9LR9274V20283'],
        'otherOldImages':'Some tiny/blurred serials, three generic box fronts and one redacted label cannot be read fully.',
        'candidateSerials':['9LT2813X20264','9LR9273V20158'],'knownReadableSerialMatches':[],
        'physicalUnitIndependenceVerified':False}
    save(RUN/'identity-audit-v002.json',{'utc':now(),'formalCount':1573,'candidateCount':60,
        'supersedes':'identity-audit.json; two uncertain R3-4100 visual transcriptions corrected and explicitly marked uncertain',
        'sameModelFormalRowsCompared':sum(model(r) in {x['model'] for x in final['rows']} for r in old),
        'previousVisualIndexRowsRevalidatedByFreshSha':len(legacy),'priorVisualEvidence':prior,
        'additionalDirectVisualReview':direct,'cachedOcrUsedAsUnverifiedCrossCheckOnly':True,
        'rows':results,'candidatePairMatches':pairs,'unexpectedMatches':matches+pairs,
        'limitation':'No known readable serial/FPO match; incomplete legacy readings cannot prove physical independence. All independentUnitVerified=false.',
        'evidenceIndexes':evidence})
    assert not matches and not pairs,'Identity token match; inspect before admission.'
    print(json.dumps({'identityAudit':'pass','sameModelRows':sum(model(r) in {x['model'] for x in final['rows']} for r in old),
        'formalTokenMatches':len(matches),'batchTokenMatches':len(pairs)}),flush=True)

def admit():
    assert not (RUN/'copy-ledger.json').exists() and not (RUN/'split-plan.json').exists(),'Existing admission; inspect instead of repeating.'
    final=read(FINAL);old=read(PLAN);base_rows=old['rows'];rows=copy.deepcopy(final['rows'])
    assert sha(FINAL)=='50e6f88425a13da24595f3b4c37bffdb3bff97201297d55e5ea0f08cd304dd24'
    assert sha(PLAN)==PLAN_SHA and len(base_rows)==1573 and len(rows)==60
    crpath=OUT/'claude-final-list-check.json';cr=read(crpath)
    assert cr['result']=='agree' and cr['rows']==60 and cr['quota']==59 and cr['extra']==1
    assert cr['fileSha256prefix']==sha(FINAL)[:len(cr['fileSha256prefix'])] and cr['shaAllMatch'] and cr['distinctEntityGroups']
    save(RUN/'claude-list-confirmation.json',{'bridgeMessage':222,'record':str(crpath),
        'recordSha256':sha(crpath),'finalListSha256':sha(FINAL),'result':'agree'})
    assert not read(RUN/'dedup-audit.json')['unexpectedMatches']
    assert not read(RUN/'identity-audit-v002.json')['unexpectedMatches']
    for p,h in read(RUN/'input-records.json').items():assert sha(p)==h, 'Input record changed.'
    before_check=protected_check(); save(RUN/'protected-immediately-before-copy.json',before_check)
    assert set(map(str,inventory()))=={str(Path(r['path']).resolve()) for r in base_rows}
    fingerprints={x['path']:x for x in read(RUN/'candidate-fingerprints.json')}
    oldgroups={r.get('entityGroup') or r.get('jointGroup') for r in base_rows}
    assert len({r['entityGroup'] for r in rows})==60
    for r in rows:
        src=Path(r['sourcePath']);dest=Path(r['destinationPath'])
        assert src.parent==ARCHIVE/r['model']/'盒裝' and dest.parent==DATA/r['model']/'盒裝'
        assert src.suffix==dest.suffix and sha(src)==r['sha256']
        assert not r['sha256'].startswith(FORBIDDEN)
        assert r['entityGroup'] not in oldgroups
        verify_name(dest)
    assert sum(r['countsTowardQuota'] for r in rows)==59
    assert [r['sha256'][:10] for r in rows if r['quotaRole']=='extra']==['21737c648d']
    assert shutil.disk_usage(DATA).free>2*sum(Path(r['sourcePath']).stat().st_size for r in rows)
    # Only after every candidate, destination, input and protected file passes, begin copies.
    receipts=[];newrows=[];parents=[]
    for i,r in enumerate(rows,1):
        src=Path(r['sourcePath']);dest=Path(r['destinationPath']);verify_name(dest)
        with src.open('rb') as source,dest.open('xb') as destination:shutil.copyfileobj(source,destination)
        assert sha(dest)==sha(src)==r['sha256']
        h,_=fp(dest);original=fingerprints[str(src.resolve())]
        assert all(h[k]==original[k] for k in ['sha256','pixelHash','dhash','width','height'])
        receipt={'utc':now(),'index':i,'id':r['id'],'model':r['model'],'sourcePath':str(src),
            'destinationPath':str(dest),'sha256':r['sha256'],'entityGroup':r['entityGroup'],
            'quotaRole':r['quotaRole'],'split':'train','exclusiveCreate':True,'postCopyShaVerified':True,
            'postCopyPixelAndDhashVerified':True,'bytesCopiedWithoutReencoding':True,'bytes':dest.stat().st_size}
        save(RUN/f'copy-receipt-{i:02d}.json',receipt);receipts.append(receipt)
        r.update({k:v for k,v in h.items() if k!='path'})
        r.update(path=str(dest),file=dest.relative_to(DATA).as_posix(),sourcePath=str(src),
            origin='new',key='new:'+r['sha256'],relative=dest.relative_to(DATA).as_posix(),
            jointGroup='entity:'+r['entityGroup'],admissionExecuted=True,admissionStatus='admitted-user-authorized',
            reviewedApprovedManifest=str(FINAL),claudeReviewStatus='reviewed',
            reason='Train-only existing-class boxed top-up; frozen 1573 prefix unchanged.',
            trainingExecuted=False,inferenceExecutedDuringAdmission=False,reencodedDuringAdmission=False)
        r.setdefault('sourcePageVerified',False);r.setdefault('imageToPageMatchVerified',False)
        assert all(k in r for k in ['entityGroup','reading','sourceUrl','verdict','claudeReviewRecord','quotaRole','countsTowardQuota'])
        if r['isDerived']:
            assert not r['parentIncludedInRun'] and not r['countsAsIndependentCpu']
            parent=Path(r['parentPath']);assert sha(parent)==r['parentSha256']
            parents.append({'id':r['derivedFrom'],'path':str(parent),'sha256':r['parentSha256'],
                'entityGroup':r['entityGroup'],'childId':r['id'],'childFormalPath':str(dest),
                'includedInRun':False,'split':None,'trainable':False,'requiredSplitIfAdmitted':'train',
                'mustShareSplitWith':r['id'],'reason':'Only approved crop admitted; parent retained unchanged outside formal dataset.'})
        newrows.append(r)
        if i%20==0:print(json.dumps({'exclusiveCopiesShaVerified':i,'total':60}),flush=True)
    combined=copy.deepcopy(base_rows)+newrows
    assert combined[:1573]==base_rows and len(combined)==1633
    assert all(r['split']=='train' and not r['independentUnitVerified'] and not r['trainingExecuted'] for r in newrows)
    assert next(r for r in combined if r['sha256'].startswith('2263f995f4'))['catalogRender'] is True
    assert not any(p['sha256'] in {r['sha256'] for r in combined} for p in parents)
    changes=[]
    for m in sorted({r['model'] for r in rows}):
        additions=[r for r in newrows if r['model']==m]
        b,a=groups(base_rows,m),groups(combined,m)
        bt,at=groups(base_rows,m,'train'),groups(combined,m,'train')
        changes.append({'model':m,'category':'盒裝','usableGroupsBefore':len(b),'usableGroupsAfter':len(a),
            'trainGroupsBefore':len(bt),'trainGroupsAfter':len(at),'addedFiles':len(additions),
            'addedGroups':len(a)-len(b),'quotaGroupsAdded':sum(r['countsTowardQuota'] for r in additions),
            'extraGroupsAdded':sum(not r['countsTowardQuota'] for r in additions),
            'countsAreNotVerifiedPhysicalCpuCounts':True})
        assert len(a)-len(b)==len(additions) and len(a)>=3 and len(at)>=2
    plan={'planOnly':True,'trainingExecuted':False,'baseline':final['baseline'],
        'finalAdmissionList':str(FINAL),'finalAdmissionListSha256':sha(FINAL),
        'summary':{'oldRows':1573,'newRows':60,'registeredTotal':1633,'newTrain':60,'newValidation':0,
            'newTest':0,'newHoldout':0,'oldRowsChanged':0,'oldRowsMovedSplit':0,
            'newEntityGroups':60,'quotaGroups':59,'extraGroups':1,'addedBoxedFiles':60,'addedBareFiles':0,
            'externalParentsNotIncluded':2},'rows':combined}
    save(RUN/'manifest-topup.json',newrows);save(RUN/'copy-ledger.json',receipts)
    save(RUN/'external-parents.json',parents);save(RUN/'group-count-changes.json',changes)
    save(RUN/'split-plan.json',plan)
    actual=inventory();assert len(actual)==1633 and set(map(str,actual))=={str(Path(r['path']).resolve()) for r in combined}
    assert read(RUN/'split-plan.json')['rows'][:1573]==read(PLAN)['rows'] and sha(PLAN)==PLAN_SHA
    for r in combined:assert sha(r['path'])==r['sha256']
    for r in final['rows']:assert sha(r['sourcePath'])==r['sha256']
    after=protected_check([r['destinationPath'] for r in rows]);save(RUN/'protected-after.json',after)
    complete={'utc':now(),'formalCopies':60,'quotaGroups':59,'extraGroups':1,'models':45,
        'registeredFormalTotal':1633,'prefix1573ExactlyEqual':True,'allNewSplits':'train',
        'splitPlan':str(RUN/'split-plan.json'),'splitPlanSha256':sha(RUN/'split-plan.json'),
        'finalList':str(FINAL),'finalListSha256':sha(FINAL),'copyLedger':str(RUN/'copy-ledger.json'),
        'copyLedgerSha256':sha(RUN/'copy-ledger.json'),'groupCountChanges':str(RUN/'group-count-changes.json'),
        'protectedFilesUnchanged':after['filesChecked'],'protectedChanged':[],'protectedMissing':[],
        'protectedUnexpectedAdded':[],'dedupUnexpectedMatches':0,'unexpectedIdentityMatches':0,
        'oldRunsModelsWebsiteAndPendingSourcesUnchanged':True,'trainingExecuted':False,
        'packagesInstalled':False,'filesDeletedOrMoved':False,'commitOrPushPerformed':False}
    save(RUN/'admission-complete.json',complete)
    lines=['# 第二輪盒裝入庫結果','',
        '60 檔／60 來源組（59 配額＋1 額外），全部 train。正式列數 1573 → 1633；前 1573 列逐列逐欄完全相同。',
        '',f"新 plan：`{RUN/'split-plan.json'}`",f"SHA-256：`{sha(RUN/'split-plan.json')}`",'',
        f"全庫 SHA／EXIF 像素／dHash≤8 且 RGB MAE<18：0 命中；序號/FPO：0 已知命中。Protected {after['filesChecked']} 檔 changed=0、missing=0、unexpectedAdded=0。",
        '', '可用組指目前有 split 的來源／影像組，非已證實不同實體 CPU；所有新列 independentUnitVerified=false。',
        '', '| 型號 | 盒裝可用組（前→後） | train 組（前→後） | 配額新增 | 額外新增 |',
        '|---|---:|---:|---:|---:|']
    for c in changes:lines.append(f"| {c['model']} | {c['usableGroupsBefore']} → {c['usableGroupsAfter']} | {c['trainGroupsBefore']} → {c['trainGroupsAfter']} | {c['quotaGroupsAdded']} | {c['extraGroupsAdded']} |")
    lines+=['','## 新檔與 SHA-256','','| 新檔路徑 | SHA-256 | entityGroup |','|---|---|---|']
    for r in receipts:lines.append(f"| {r['destinationPath']} | `{r['sha256']}` | {r['entityGroup']} |")
    with (RUN/'admission-report.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
    print(json.dumps(complete,ensure_ascii=True),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['identity','admit'])
    args=parser.parse_args();{'identity':identity,'admit':admit}[args.phase]()
