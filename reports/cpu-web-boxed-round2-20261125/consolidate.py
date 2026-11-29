"""Versioned, pending-only eligibility index; never edits originals or earlier reports."""
import copy
from collections import Counter
from collect import *

need2='R3-4100|R5-5600GT|R5-9600|R7-5700|R7-5800XT|R7-8700F|Ultra 5 250K Plus|Ultra 9 285K|i9-12900K|i9-13900K|i9-13900KS|i9-14900F|i9-14900K|i9-14900KS'.split('|')
need1='R3-3200G|R5-3400G|R5-3600|R5-4600G|R5-5500X3D|R5-5600|R5-5600G|R5-5600XT|R5-7500F|R5-8400F|R5-8500G|R7-5700G|R7-5700X|R7-5700X3D|R7-5800X|R7-5800X3D|R7-7700|R7-9850X3D|R9-9950X3D2|Ultra 5 225|Ultra 5 235|Ultra 5 245K|Ultra 5 250KF Plus|Ultra 7 265F|Ultra 7 270K Plus|Ultra 9 285|i5-12600|i5-14400|i9-12900|i9-12900F|i9-12900KS'.split('|')
assert len(need2)==14 and len(need1)==31
rows=[]
files={1:'batch01.json',2:'batch02-v002.json',3:'batch03-v002.json',4:'batch04.json',5:'batch05.json',6:'batch06.json',7:'batch07.json',8:'batch08.json',9:'batch09.json'}
for n,f in files.items():
    review_path=OUT/f'claude-review-batch{n:02d}.json';reviews=read(review_path)['rows']
    candidates=read(OUT/f)['rows']
    if n==4:candidates+=read(OUT/'crop04-independent-audit.json')['rows']
    for raw in candidates:
        r=copy.deepcopy(raw);h=r['sha256'][:10]
        key='ba820a8ae6' if h=='3f57a87c9c' else h
        cr=next(x for x in reviews if x.get('sha256prefix',x.get('sha256Prefix'))==key)
        assert cr['verdict'].startswith('pass'),(n,h,cr)
        r['readingBeforeReconciliation']=r.get('reading',{})
        r['reading']=copy.deepcopy(cr.get('reading',{}));r['reading'].setdefault('model',r['model'])
        r.update(claudeVerdict=cr['verdict'],claudeReviewStatus='reviewed-pass',codexVerdict='pass-derivative' if r.get('derivedFrom') else 'pass',claudeReviewRecord=str(review_path),claudeReviewDetails=cr,
                 sourceBatch=str(OUT/f),countsTowardQuota=True,countsAsNewGroup=True,quotaRole='round2-boxed',independentUnitVerified=False,trainable=False,split=None,admissionExecuted=False,trainingExecuted=False)
        # Namespaced by model so identical source-photo labels in different models never merge.
        r['entityGroup']='round2:'+r['model']+':'+cr['entityGroup']
        if h=='1f3422dd58':
            newcopy=r['path'];r['path']=r['existingPendingPath'];r['reusedExistingPending']=True;r['sameShaNewCopyNotCounted']=newcopy
            r['id']='codex20261125:i9-13900KS:1f3422dd58'
            r['reconciliationNote']='Promoted existing alternative-not-counted pending original under main188 window rule. Earlier reports and files remain untouched. New duplicate download does not count separately.'
        if h=='3f57a87c9c':r['isDerived']=True;r['countsAsIndependentCpu']=False
        r.pop('title',None);rows.append(r)
for batch in [1,2]:
    for raw in read(OUT/f'claude-batch{batch:02d}-independent-audit.json')['rows']:
        if not raw.get('countsTowardQuota'):continue
        r=copy.deepcopy(raw);r.update(claudeVerdict='pass-derivative' if r.get('derivedFrom') else 'pass',claudeReviewStatus='reviewed-pass',codexVerdict='pass-derivative' if r.get('derivedFrom') else 'pass',
          claudeReviewRecord=str(OUT/f'claude-r2-batch{batch:02d}.json'),codexReviewRecord=str(OUT/f'claude-batch{batch:02d}-independent-audit.json'),countsTowardQuota=True,countsAsNewGroup=True,quotaRole='round2-boxed',independentUnitVerified=False,trainable=False,split=None,admissionExecuted=False,trainingExecuted=False)
        if r.get('derivedFrom'):r.update(countsAsIndependentCpu=False,isDerived=True,parentSha256=r['crop'] and r['crop'].get('parentSha256') or '534d26b10ac257019e5d0e09d09e78cc0dd6f2a5dd2630aaf4bbb1ae4094845c',parentPath=str(Path(r['path']).with_name('claude_20261125_Ultra 5 250KF Plus_534d26b10a.jpg')),cropBoxXYXY=[0,0,860,539])
        r.pop('title',None);rows.append(r)
assert len(rows)==55 and len({r['sha256'] for r in rows})==55
counts=Counter(r['model'] for r in rows)
quota=[{'model':m,'appearance':'boxed','requestedAdditionalGroups':2 if m in need2 else 1,'bothReviewedGroups':counts[m],'remainingGroups':max(0,(2 if m in need2 else 1)-counts[m])} for m in need2+need1]
assert sum(r['remainingGroups'] for r in quota)==4
out={'date':'2026-11-25','status':'pending-collection-only','baseline':read(OUT/'baseline.json'),'targetGroups':59,'bothApprovedGroups':len(rows),'remainingGroups':4,'quota':quota,'rows':rows,
     'physicalUnitCaution':'Counts are usable source-photo groups, not verified physical CPU units; all independentUnitVerified=false.',
     'admissionExecuted':False,'trainingExecuted':False,'finalAdmissionAuthorized':False}
save(OUT/'approved-pending-v001.json',out)
save(OUT/'quota-progress-v001.json',{'targetGroups':59,'bothApprovedGroups':55,'remainingGroups':4,'rows':quota,'delegatedFallback':'codex-fallback-03.json','admissionExecuted':False,'trainingExecuted':False})
selected_paths={r['path'] for r in rows};selected_hashes={r['sha256'] for r in rows}
support={s['path'] for r in rows for s in r.get('sameSourceSupportingViews',[])}
reasons={'9a2a20f377':'Existing formal derivative parent X233K597; same entity, not a new group.','52f761b058':'Existing formal derivative parent X517J390; same entity, not a new group.',
 'acef69b8aa':'SHA-identical to formal 14900F.','0f8480db77':'SHA-identical to formal 265F.','2f4bbf67ed':'SHA-identical to formal 265F.','e9fec94629':'Recompressed formal 285K box001: dHash0/MAE0.03067.',
 'c1457992f6':'SHA-identical to formal 285 box.','724b3dc7eb':'Near threshold hit with formal i3-12100 box039; held, not counted.',
 'e1d89bc3c6':'Extra 9600 reserve not counted; shipping contact label in background.','55d6810b9e':'FPO digitally blacked out; also bare CPU, not boxed.','377d4ee249':'FPO digitally redacted through window.',
 '045973dcf8':'Box label contains digital mosaic.', 'ba820a8ae6':'Watermarked parent; only reviewed lossless crop is eligible.','534d26b10a':'Stitched parent; only reviewed first-photo crop is eligible.'}
assets={}
for n in range(1,44):
    p=OUT/f'fetch{n:02d}.json'
    if not p.exists():continue
    for r in read(p):
        if r.get('fetchStatus')!='saved-original':continue
        path=r['path'];h=r['sha256'];status='reviewed-pass' if path in selected_paths else 'duplicate-copy-not-counted' if h in selected_hashes else 'identity-support-only' if path in support else 'not-approved-not-counted'
        item=assets.setdefault(path,{'path':path,'sha256':h,'model':r['model'],'sourceUrls':[],'status':status,'trainable':False,'split':None,'countsTowardQuota':path in selected_paths,
            'reason':reasons.get(h[:10],'See source batch and review. Unselected assets are not eligible; no inference of approval.')})
        if r['sourceUrl'] not in item['sourceUrls']:item['sourceUrls'].append(r['sourceUrl'])
save(OUT/'staged-assets-triage-v001.json',{'note':'Original exploratory downloads retained because user forbids deleting files. Only approved-pending index controls eligibility; this inventory is not an admission manifest.','counts':dict(Counter(r['status'] for r in assets.values())),'rows':list(assets.values()),'admissionExecuted':False,'trainingExecuted':False})
print('Approved',len(rows),'remaining',[(r['model'],r['remainingGroups']) for r in quota if r['remainingGroups']],'staged assets',len(assets))
