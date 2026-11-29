"""Append versioned pending-only status; independently audit Claude derivatives."""
import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

sys.dont_write_bytecode=True
from collect import OUT, ROOT, DEST, PLAN, read, save_new, fp, sha

rows={}
for p in sorted(OUT.glob('batch*-fetch-results.json')):
    for row in read(p):
        if row.get('fetchStatus')=='saved-original': rows[row['sha256']]=row
for pattern in ['batch*-fetch-results-audited.json','batch*-visual-request.json']:
    for p in sorted(OUT.glob(pattern)):
        for row in read(p): rows[row['sha256']]=row

review_sources=[]
for p in sorted(OUT.glob('claude-review-batch*.json')):
    review_sources.append({'path':str(p),'sha256':sha(p)})
    for decision in read(p).get('rows',[]):
        token=decision.get('sha256') or decision.get('sha256prefix')
        if not token:
            match=re.search(r'\b[0-9a-f]{10}\b',decision.get('file',''))
            token=match.group() if match else None
        matches=[h for h in rows if token and h.startswith(token)]
        if len(matches)!=1:
            raise RuntimeError('Cannot unambiguously match Claude review row '+str(decision))
        r=rows[matches[0]]
        r['claudeDecision']=decision;r['claudeReviewPath']=str(p)
        verdict=decision['verdict']
        r['claudeVerdict']=verdict
        r['claudeReviewStatus']='approved-pending-only' if verdict.startswith('pass') else 'rejected-by-claude' if verdict.startswith(('reject','uncertain')) else verdict
        if 'reading' in decision:r['reading']=decision['reading']
        if 'entityGroup' in decision:r['entityGroup']=decision['entityGroup']
        if r.get('reading'):
            ident=r['reading'].get('serial') or r['reading'].get('fpo')
            if isinstance(ident,str) and re.fullmatch(r'[A-Z0-9]{7,16}',ident):
                r.setdefault('entityGroup','web20261124:'+r['model']+':'+ident)
        r['trainable']=False;r['split']=None;r['independentUnitVerified']=False

crop_checks=[]
for p in sorted(OUT.glob('claude-crop-*.json')):
    c=read(p)
    if not isinstance(c,dict) or 'parentPath' not in c:continue
    parent=Path(c['parentPath']);child=Path(c['path'])
    assert child.resolve().is_relative_to(DEST.resolve())
    assert sha(parent)==c['parentSha256'] and sha(child)==c['sha256']
    with Image.open(parent) as raw, Image.open(child) as made:
        source=ImageOps.exif_transpose(raw).convert('RGB')
        actual=ImageOps.exif_transpose(made).convert('RGB')
        expected=source.crop(tuple(c['cropBoxXYXY']))
        assert actual.size==expected.size and actual.tobytes()==expected.tobytes()
        rgb_hash=hashlib.sha256(actual.tobytes()).hexdigest()
        if c.get('pixelHashRgbOnly'): assert rgb_hash==c['pixelHashRgbOnly']
    h,thumb=fp(child)
    original=rows[c['parentSha256']]
    original.setdefault('derivedImages',[]).append(dict(c,codexFingerprint=h,codexPixelEqualityVerified=True))
    original['originalRetainedUnmodified']=True
    original['originalUsableWithoutCrop']=False
    original['entityGroup']=c['entityGroup']
    derivative=dict(original)
    derivative.update({'id':c['id'],'path':str(child),'sha256':c['sha256'],'fingerprint':h,
                       'derivedFrom':c['derivedFrom'],'mustShareSplitWith':c['mustShareSplitWith'],
                       'derivedImages':[],'countsAsIndependentCpu':False,'claudeVerdict':'pass-derivative',
                       'claudeReviewStatus':'approved-pending-only','cropRecord':str(p),
                       'cropBoxXYXY':c['cropBoxXYXY'],'originalUsableWithoutCrop':True})
    rows[c['sha256']]=derivative
    crop_checks.append({'path':str(p),'derivedImage':str(child),'fingerprint':h,'pixelHashRgbOnly':rgb_hash,'pixelEquality':True})

refs=read(OUT/'formal-fingerprints.json')
formal_thumbs=np.load(OUT/'formal-thumbs.npz')['thumbs']
own=[fp(Path(r['path'])) for r in rows.values()]
for r in rows.values():
    h,t=next((h,t) for h,t in own if h['path']==r['path'])
    r['fingerprint']=h
    hits=[]
    for oh,ot in list(zip(refs,formal_thumbs))+own:
        if oh['path']==h['path']:continue
        distance=(int(h['dhash'])^int(oh['dhash'])).bit_count()
        mae=float(np.abs(t.astype(np.int16)-ot.astype(np.int16)).mean()) if distance<=8 else None
        if h['sha256']==oh['sha256'] or h['pixelHash']==oh['pixelHash'] or (distance<=8 and mae<18):
            hits.append({'path':oh['path'],'shaMatch':h['sha256']==oh['sha256'],'pixelMatch':h['pixelHash']==oh['pixelHash'],'dhashDistance':distance,'mae24':mae,'referenceType':'formal' if any(oh['path']==x['path'] for x in refs) else 'pending'})
    r['currentDedupMatches']=hits
    r['currentFormalDuplicateMatches']=[x for x in hits if x['referenceType']=='formal']
    r['trainable']=False;r['split']=None
    r['sourceDownloadedOriginalConfirmedByUser']=False
    if 'phoronix.net/image.php' in r.get('imageUrl',''):
        r['imageToPageMatchVerified']=False
        r['imageToPageMatchNote']='Full-resolution variant of the indexed review photo; exact full URL not verified in source HTML.'

# A large original replaces its same-photo thumbnail; never count both as new groups.
for r in rows.values():
    if r.get('replaces') and r.get('claudeVerdict','').startswith('pass'):
        for parent in rows.values():
            if parent['id']==r['replaces']:
                parent['supersededBy']=r['id'];parent['countsTowardQuota']=False

for r in rows.values():
    if r.get('claudeReviewStatus')=='pending' and r.get('codexPrecheck','').startswith('rejected'):
        r['claudeReviewStatus']='rejected-by-codex'
        r['claudeAcknowledgement']='AI Bridge main #127 agreed these are not candidates.'
    if r.get('supersededBy'):
        r['claudeReviewStatus']='superseded'

groups=set()
for r in rows.values():
    eligible=r.get('claudeVerdict','').startswith('pass') and not r.get('supersededBy') and not r['currentFormalDuplicateMatches'] and r.get('originalUsableWithoutCrop') is not False
    r['countsTowardQuota']=eligible
    if eligible:groups.add((r['model'],r['appearance'],r.get('entityGroup') or r.get('suggestedEntityGroup') or r['id']))

target=read(ROOT/'reports/cpu-photo-collection-plan-20261124/combined-collection-plan.json')['wave1']
coverage=[]
for key,appearance in [('bare','bare'),('boxed','boxed')]:
    for t in target[key]:
        count=len({g for g in groups if g[:2]==(t['model'],appearance)})
        coverage.append({'model':t['model'],'appearance':appearance,'target':t['wave1'],'approvedGroups':count,'remaining':max(0,t['wave1']-count)})
version=1
while (OUT/('collection-status-v%03d.json'%version)).exists():version+=1
value={'utc':datetime.now(timezone.utc).isoformat(),'pendingOnly':True,'trainingExecuted':False,'baselinePlan':str(PLAN),'baselineSha256':sha(PLAN),'registeredRows':1531,'reviewSources':review_sources,'cropChecks':crop_checks,'coverage':coverage,'approvedAppearanceGroups':len(groups),'remainingAppearanceGroups':sum(x['remaining'] for x in coverage),'rows':list(rows.values())}
assert value['baselineSha256']==read(OUT/'baseline.json')['sha256']
save_new(OUT/('collection-status-v%03d.json'%version),value)
for model in {r['model'] for r in rows.values()}:
    save_new(DEST/model/('pending_web_20261124_status_v%03d.json'%version),{**{k:v for k,v in value.items() if k not in ('rows','coverage','cropChecks')},'rows':[r for r in value['rows'] if r['model']==model],'coverage':[r for r in coverage if r['model']==model],'cropChecks':[r for r in crop_checks if r['fingerprint']['sha256'] in {x['sha256'] for x in rows.values() if x['model']==model}]})
print(json.dumps({'version':version,'images':len(rows),'approvedGroups':len(groups),'remaining':value['remainingAppearanceGroups'],'cropChecks':len(crop_checks),'formalDuplicatePasses':[r['id'] for r in rows.values() if r.get('claudeVerdict','').startswith('pass') and r['currentFormalDuplicateMatches']]}))
