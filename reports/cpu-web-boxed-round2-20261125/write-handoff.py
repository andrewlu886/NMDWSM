from collect import *
a=read(OUT/'approved-pending-v002.json');pending=[]
for r in read(OUT/'batch10.json')['rows']:
    pending.append({'model':r['model'],'path':r['path'],'sha256':r['sha256'],'sourceUrl':r['sourceUrl'],'codexVerdict':'pass-pending-claude','claudeVerdict':'pending','countsTowardQuota':False,'trainable':False,'split':None,
                    'note':'Only one of two 12900K photos is needed; second reserve is not another quota group.' if r['model']=='i9-12900K' else 'Existing pending original; category-only source remains unverified.'})
r=read(OUT/'claude-batch03-precheck-audit.json')['rows'][0]
pending.append({'model':r['model'],'path':r['path'],'sha256':r['sha256'],'sourceUrl':r['sourceUrl'],'codexVerdict':'pass-pending-claude-finalization','claudeVerdict':'pending','countsTowardQuota':False,'trainable':False,'split':None})
save(OUT/'handoff-state-v001.json',{'date':'2026-11-25','status':'awaiting external Claude review; no further duplicate queries needed','bothApprovedSourceGroups':55,'targetSourceGroups':59,'approvedIndex':str(OUT/'approved-pending-v002.json'),
 'pendingCandidateFiles':pending,'pendingQuotaGroups':3,'pendingModelGroups':['i9-12900K','i9-12900KS','i9-13900K'],
 'stillNoQualifiedCandidate':[{'model':'i9-13900KS','groups':1,'reason':'Other public samples lack full model on the outer box or have edited FPO, are bare CPU/inner holder, or match existing groups.','fallbackRecord':str(OUT/'codex-fallback-03.json'),
 'additionalFailedChecks':[{'source':'https://news.mynavi.jp/article/20230224-2601169/','imageSha256Prefix':'bb3b5ac24c','reason':'Generic 13th-gen Special Edition fronts without complete SKU.'},
 {'source':'https://www.golem.de/news/intel-core-i9-13900ks-im-test-die-6-ghz-cpu-fuer-enthusiasten-2304-173281.html','imageSha256Prefix':'a716be5703','reason':'Full SKU is only on bare CPU outside box; FPO X248H970 already represented in formal bare images.'},
 {'source':'https://www.ricardo.ch/de/a/intel-core-i9-13900ks-special-edition-24-core-6ghz-turbo-1244759710/','imageSha256Prefix':'28f0834bd4','reason':'Only generic Special Edition on box; complete model appears on CPU outside box.'}]}],
 'claudeMessages':['main212','main213','main215','main216','main217'],'claudeLastSubmissionNotYetReadAtCheck':True,
 'dedupReconciliation':str(OUT/'dedup-reconciliation-v001.json'),'protectedRecord':str(OUT/'protected-after-v002.json'),'formalRowsUnchanged':1573,'admissionExecuted':False,'trainingExecuted':False,
 'note':'Do not count pending candidates as approved. Old reports and all originals are preserved. No new run or admission manifest has been created.'})
approved={r['path']:r for r in a['rows']};approved_sha={r['sha256'] for r in a['rows']};assets={}
for n in range(1,46):
    p=OUT/f'fetch{n:02d}.json'
    if not p.exists():continue
    for r in read(p):
        if r.get('fetchStatus')!='saved-original':continue
        assets.setdefault(r['path'],{'path':r['path'],'sha256':r['sha256'],'model':r['model'],'sourceUrl':r['sourceUrl'],
            'status':'reviewed-pass' if r['path'] in approved else 'duplicate-copy-not-counted' if r['sha256'] in approved_sha else 'not-approved-not-counted',
            'trainable':False,'split':None,'countsTowardQuota':r['path'] in approved})
for r in a['rows']:
    assets[r['path']]={'path':r['path'],'sha256':r['sha256'],'model':r['model'],'sourceUrl':r['sourceUrl'],'status':'reviewed-pass','trainable':False,'split':None,'countsTowardQuota':True}
for r in pending:assets[r['path']]={**r,'status':'awaiting-claude','countsTowardQuota':False}
save(OUT/'staged-assets-triage-v002.json',{'note':'Eligibility is controlled by approved-pending-v002.json only. Exploratory originals retained; unselected/backup/pending files are never counted or admitted.','rows':list(assets.values()),'admissionExecuted':False,'trainingExecuted':False})
print('55 approved, 3 candidate quota groups pending, 1 no qualified candidate')
