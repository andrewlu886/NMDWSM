"""Independent review and versioned pending-only reconciliation; no admission."""
import copy
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps
from codex_collect import OUT, PLAN, fp, read, save, sha

source=OUT/'claude-batch03.json'
original=read(source)
audit=read(OUT/'codex-claude-batch03-fingerprints.json')
access={r['id']:r for r in read(OUT/'codex-claude-batch03-access.json')}
same_model=read(OUT/'codex-same-model-review173-index.json')
assert len(audit['rows'])==5
assert all(not r['codexDedup']['matches'] for r in audit['rows'])

parent=original['rows'][-1]
crop=parent['crop']
parent_im=ImageOps.exif_transpose(Image.open(parent['path'])).convert('RGB')
crop_im=ImageOps.exif_transpose(Image.open(crop['path'])).convert('RGB')
expected=parent_im.crop(tuple(crop['cropBoxXYXY']))
pixel_equal=expected.size==crop_im.size and np.array_equal(np.asarray(expected),np.asarray(crop_im))
assert pixel_equal and crop_im.size==(390,470)
assert sha(parent['path'])==parent['sha256'] and sha(crop['path'])==crop['sha256']

evidence=[
 {'url':'https://www.intel.com/content/www/us/en/products/sku/241065/intel-core-ultra-7-processor-265t-30m-cache-up-to-5-30-ghz/ordering.html',
  'publisher':'Intel','observed':'2026-11-25','claim':'Official Core Ultra 7 265T ordering page lists SRQCS / AT807680640E / B0.'},
 {'url':'https://www.intel.com/content/www/us/en/products/sku/241876/intel-core-ultra-5-processor-245-24m-cache-up-to-5-10-ghz/ordering.html',
  'publisher':'Intel','observed':'2026-11-25','claim':'Official Core Ultra 5 245 ordering page lists SRVFE and Q4YV; SRQCS is not listed.'},
 {'url':parent['sourceUrl'],'publisher':'Allround-PC','observed':'2026-11-25',
  'claim':'Prelaunch news dated 2025-01-05; relays leaked marketplace pictures, does not independently establish sample identity.'},
]
save(OUT/'codex-ultra245-spec-evidence.json',{'sources':evidence,
 'observedImageReading':{'model':'Ultra 5 245','sSpec':'SRQCS','fpo':'V435I443'},
 'conclusion':'uncertain-spec-code-conflict; cannot establish legitimate 245 stepping/sample status from this image.',
 'inferenceLimits':'Does not prove counterfeit or editing; does not authorize relabeling the image as 265T.',
 'trainable':False,'split':None})

review_rows=[]
for r in audit['rows']:
    r=copy.deepcopy(r)
    is_crop=r.get('kind')=='cpu-crop'
    orig_id=r['derivedFrom'] if is_crop else r['id']
    check=access[orig_id]
    assert check['imageUrlCheck']['downloadedShaMatchesLocal']
    assert check['sourceUrlCheck']['imageUrlSeenInHtml']
    r.update({'sourcePageVerified':True,'imageToPageMatchVerified':True,
              'sourceAccessAudit':check,'visualReviewCompleted':True,'viewedAtOriginalResolution':True,
              'trainable':False,'split':None,'independentUnitVerified':False,
              'claudeVerdict':'pass-proposed-by-finder','claudeReviewStatus':'independently-reviewed',
              'countsTowardQuota':False,'countsAsNewGroup':False})
    h=r['sha256'][:10]
    if h=='269c5c2b7e':
        r.update({'codexVerdict':'pass','verdict':'pass',
                  'reading':{'model':'AMD Ryzen 5 5600XT','serial':'9AES312T40678'},
                  'entityGroup':'claude20261125:R5-5600XT:box:9AES312T40678',
                  'groupingNote':'AMD full serial; different from 9AER360T40523.',
                  'countsTowardQuota':True,'countsAsNewGroup':True})
    elif h=='7ac4eed430':
        r.update({'codexVerdict':'pass','verdict':'pass',
                  'reading':{'model':'AMD Ryzen 5 5600XT','serial':'9AER360T40523'},
                  'entityGroup':'claude20261125:R5-5600XT:box:9AER360T40523',
                  'groupingNote':'AMD full serial; different from 9AES312T40678.',
                  'countsTowardQuota':True,'countsAsNewGroup':True})
    elif h=='576f1c11e8':
        r.update({'codexVerdict':'pass','verdict':'pass',
                  'reading':{'model':'AMD Ryzen 5 5500X3D','serial':None},
                  'groupingNote':'Source-photo grouping per user rule; serial outside frame, physical independence unverified.',
                  'countsTowardQuota':True,'countsAsNewGroup':True})
    else:
        assert r['model']=='Ultra 5 245'
        r.update({'codexVerdict':'uncertain-spec-code-conflict','verdict':'uncertain-spec-code-conflict',
                  'reading':{'model':'INTEL CORE ULTRA 5 / 245','sSpec':'SRQCS','fpo':'V435I443'},
                  'groupingNote':'Intel claimed model plus FPO; parent, crop, and second photographed chip must not count as separate groups.',
                  'specEvidence':str(OUT/'codex-ultra245-spec-evidence.json'),
                  'reason':'Printed model conflicts with official S-spec assignment. Early stepping, sample identity, or editing cannot be established.',
                  'pixelEqualityVerified':pixel_equal if is_crop else None,
                  'admitOnly':'crop-if-identity-later-resolved'})
        if is_crop:
            r.update({'countsAsIndependentCpu':False,'derivedFrom':parent['id'],
                      'mustShareSplitWith':parent['id'],'entityGroup':parent['entityGroup']})
    review_rows.append(r)
    save(Path(r['path']).parent.parent/('codex_review_20261125_'+h+'-review173-v001.json'),r)

report={'date':'2026-11-25','reviewer':'codex','input':str(source),'rows':review_rows,
        'shaVerifiedFiles':5,'sourcePageAndRemoteImageChecks':4,
        'cropCheck':{'parentSha256':parent['sha256'],'sha256':crop['sha256'],
                     'cropBoxXYXY':crop['cropBoxXYXY'],'size':list(crop_im.size),'pixelEqualityVerified':pixel_equal,
                     'resized':False,'retouched':False},
        'sameModelComparisons':same_model,'sameModelFormalImagesViewed':20,
        'sameModelPendingImagesViewed':7,'formalReferences':1555,'pendingReferencesIncludingCandidates':146,
        'thresholdMatches':0,'approvedNewAppearanceGroups':3,'uncertainAppearanceGroups':1,
        'admissionExecuted':False,'trainingExecuted':False}
save(OUT/'codex-review-claude-batch03.json',report)

# Preserve the historical review and every previous batch. Write a new current version.
our=read(OUT/'codex-batch03-final-fingerprints.json')
their=read(OUT/'claude-review-codex-batch03.json')
their_by_hash={r['sha256prefix']:r for r in their['rows']}
for r in our['rows']:
    dec=their_by_hash[r['sha256'][:10]]
    r.update({'claudeReviewRecord':str(OUT/'claude-review-codex-batch03.json'),
              'verdict':'pass','claudeVerdict':'pass','codexVerdict':'pass',
              'claudeReviewStatus':'reviewed','countsAsNewGroup':True,
              'independentUnitVerified':False,'trainable':False,'split':None})
    if dec.get('entityGroup'):r['entityGroup']=dec['entityGroup']
    if r['sha256'].startswith('2263f995f4'):
        r.update({'userDecision':'收','userDecisionEvidence':'Direct user request this turn plus AI Bridge main175',
                  'catalogRender':True,'imageNature':'official catalog render, accepted by user',
                  'groupingBasis':'source artwork/photo group; not a verified physical CPU',
                  'codexVerdict':'pass-user-decision','manualDuplicateExcluded':'ead95bea19',
                  'qualityNotes':['Official catalog render; exact model visible; user explicitly accepts it.',
                                  'Same artwork ead95bea19 is not a second group.']})
    save(Path(r['path']).parent.parent/('codex_pending_20261125_'+r['sha256'][:10]+'-v004.json'),r)
our.update({'supersedes':str(OUT/'codex-batch03.json'),'bridgeDecision':175,
            'approvedNewGroupsInThisSubmission':4,'codexPassCandidates':4,'uncertainCatalogCandidate':0,
            'admissionExecuted':False,'trainingExecuted':False})
save(OUT/'codex-batch03-v002.json',our)

# Assemble the current approved pending set, preserving known source exceptions.
pending=[]
for r in read(OUT/'codex-review-claude-batch01-v002.json')['rows']:
    if r.get('codexVerdict')=='pass':pending.append(copy.deepcopy(r))
recon=read(OUT/'codex-bridge170-171-reconciliation.json')['rows']
for r in recon:
    if r['model']!='i9-12900KS' and not r['sha256'].startswith('cbafb20c5b'):
        pending.append(copy.deepcopy(r))
pending.append(copy.deepcopy(next(r for r in read(OUT/'codex-batch01.json')['rows'] if r['model']=='i9-12900K')))
pending.append(copy.deepcopy(read(OUT/'codex-batch02.json')['rows'][0]))
assert len(pending)==9
for r in pending:
    if r.get('codexReason'):r['historicalCodexReason']=r['codexReason']
    r.update({'verdict':'pass','claudeVerdict':'pass','codexVerdict':'pass',
              'countsAsNewGroup':True,'countsTowardQuota':True,'approvalBasis':'Bridge166/170 and previous independent reviews',
              'codexReason':'Current decision follows the independent review and subsequent user decision; historical source-access limitations remain recorded.'})
    if r['model']=='i9-12900K':
        r.update({'sourcePageVerified':False,'imageToPageMatchVerified':False,
                  'userDecision':'收','userDecisionEvidence':'Bridge166, confirmed by main170 and prior user request'})
pending.extend(copy.deepcopy(our['rows']))
pending.extend(copy.deepcopy(r) for r in review_rows if r['verdict']=='pass')
assert len(pending)==16 and len({r['entityGroup'] for r in pending})==16
for r in pending:
    assert sha(r['path'])==r['sha256']
    r.update({'admissionStatus':'approved-pending-only','trainable':False,'split':None,'independentUnitVerified':False})
extra=copy.deepcopy(next(r for r in recon if r['model']=='i9-12900KS'))
extra.update({'verdict':'pass-same-entity-extra-view','entityGroup':'oldgroup:533',
              'mustShareSplitWith':'oldgroup:533','requiredSplitIfAdmitted':'train',
              'countsAsIndependentCpu':False,'countsAsNewGroup':False,'countsTowardQuota':False,
              'admissionStatus':'approved-pending-only','trainable':False,'split':None,'independentUnitVerified':False})
save(OUT/'codex-approved-pending-after175-input.json',{'rows':pending+[extra]})

plan=read(PLAN)
baseline=read(Path.cwd()/'models/cpu-vision/runs/20261124-u9285-topup/split-plan.json')
assert len(plan['rows'])==1555 and plan['rows'][:1531]==baseline['rows']
admitted=plan['rows'][1531:]
assert len(admitted)==24
assert all(sha(r['path'])==r['sha256'] and r['split']=='train' for r in admitted)
coverage=[]
for target in read(OUT.parent/'cpu-web-collection-20261124/collection-status-v006.json')['coverage']:
    model,appearance=target['model'],target['appearance']
    a=[r for r in admitted if r['model']==model and r['appearance']==appearance]
    p=[r for r in pending if r['model']==model and r['appearance']==appearance]
    remaining=max(0,target['target']-len(a)-len(p))
    within=min(len(p),max(0,target['target']-len(a)))
    coverage.append({'model':model,'appearance':appearance,'target':target['target'],
        'admittedGroups':len(a),'approvedPendingGroups':len(p),'pendingGroupsTowardTarget':within,
        'extraApprovedPendingGroups':len(p)-within,'remaining':remaining,
        'admittedFiles':[{'id':r['id'],'path':r['path'],'sha256':r['sha256'],'entityGroup':r['entityGroup']} for r in a],
        'approvedPendingFiles':[{'id':r['id'],'path':r['path'],'sha256':r['sha256'],'entityGroup':r['entityGroup']} for r in p],
        'reason':'Ultra 5 245 SRQCS conflicts with official 265T S-spec; candidate retained uncertain.' if remaining else None})
totals={'target':sum(r['target'] for r in coverage),'admitted':len(admitted),
        'approvedPendingTowardTarget':sum(r['pendingGroupsTowardTarget'] for r in coverage),
        'missing':sum(r['remaining'] for r in coverage),'extraApprovedPendingGroups':sum(r['extraApprovedPendingGroups'] for r in coverage),
        'actualApprovedPendingGroups':len(pending),'sameEntityExtraViews':1,'actualApprovedPendingFiles':len(pending)+1}
assert totals=={'target':38,'admitted':24,'approvedPendingTowardTarget':13,'missing':1,
               'extraApprovedPendingGroups':3,'actualApprovedPendingGroups':16,'sameEntityExtraViews':1,'actualApprovedPendingFiles':17}
status={'date':'2026-11-25','utc':datetime.now(timezone.utc).isoformat(),'baselinePlan':str(PLAN),
        'baselineSha256':sha(PLAN),'formalRows':1555,'first1531RowsUnchanged':True,
        'totals':totals,'coverage':coverage,'approvedPendingImages':pending,'sameEntityExtraViews':[extra],
        'uncertainImages':[r for r in review_rows if r['verdict'].startswith('uncertain')],
        'quotaMeaning':'Traceable appearance/source groups; not proven physically independent CPU counts.',
        'admissionExecutedThisTurn':False,'trainingExecuted':False}
save(OUT/'codex-first38-progress-after175.json',status)

lines=['# 首輪 38 組進度（2026-11-25）','',
       '已入庫 24 組；符合首輪缺口且通過待入庫 13 組；仍缺 Ultra 5 245 散片 1 組。',
       '另有額外通過 3 組（i3-14100F、R5-5500、R5-5600XT 各多 1 組），以及 i9-12900KS 同顆額外視角 1 張。',
       '實際通過待入庫為 16 個新外觀組＋1 張同顆額外視角，共17檔；本輪未入庫。','']
for appearance,title in [('bare','裸片／散片'),('boxed','盒裝')]:
    lines.extend(['## '+title,'','| 型號 | 目標 | 已入庫 | 通過待入庫 | 額外通過 | 仍缺 |',
                  '|---|---:|---:|---:|---:|---:|---:|'])
    for r in coverage:
        if r['appearance']==appearance:
            lines.append(f"| {r['model']} | {r['target']} | {r['admittedGroups']} | {r['pendingGroupsTowardTarget']} | {r['extraApprovedPendingGroups']} | {r['remaining']} |")
    lines.append('')
lines.extend(['## Ultra 5 245 判定','',
 '裁切 [515,690,905,1160] 為390×470，與EXIF正規化原圖對應區域逐像素相同；原圖和裁切SHA均相符。',
 '刻字為 Ultra 5 245 / SRQCS / V435I443，但 Intel 官方將 [SRQCS列為Ultra 7 265T](https://www.intel.com/content/www/us/en/products/sku/241065/intel-core-ultra-7-processor-265t-30m-cache-up-to-5-30-ghz/ordering.html)，[245官方頁列SRVFE／Q4YV](https://www.intel.com/content/www/us/en/products/sku/241876/intel-core-ultra-5-processor-245-24m-cache-up-to-5-10-ghz/ordering.html)。',
 '目前無法確認為合法不同步進或早期樣品，標為 uncertain-spec-code-conflict，不計補齊，不改標265T。','',
 '250KF Plus 2263f995f4 已依使用者「收」記為 pass、catalogRender=true，以來源圖分組；ead95bea19同底圖不另計。','',
 '資料、模型、網站和既有runs保持原狀；正式plan仍1555列。'])
with (OUT/'codex-first38-progress-after175.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
print(totals)
