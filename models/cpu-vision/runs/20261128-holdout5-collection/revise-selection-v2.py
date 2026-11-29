"""Apply authorized human review metadata corrections; never run recognition or edit images."""
import collect5 as c
import copy,json,re
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor

v1=c.read(c.RUN/'selection.json');review=c.read(c.RUN/'claude-review.json')
assert c.sha(c.RUN/'selection.json')==review['selectionSha256']=='7e035fe69c526030ceebfdbceac75582b1099c42af77c8909ed0bddf6106a7a8'
old={r['id']:r for r in v1['items']};rv={r['id']:r for r in review['items']};rows=copy.deepcopy(v1['items'])
byid={r['id']:r for r in rows};reasons=defaultdict(list)
protocol=c.read(c.RUN/'protocol.json');quota={(r['label'],cat):r[cat] for r in protocol['labelQuotas'] for cat in ['散片','盒裝']}
outnames=['selection-v2.json','selection-diff-v1-v2.json','quota-report-v2.json','missing-by-label-v2.json','source-report-v2.json','rejected-v2.json','dedup-audit-v2.json','revision-checks-v2.json','collection-report-v2.md','protected-after-v2.json','protected-diff-v2.json']
assert all(not (c.RUN/n).exists() for n in outnames),'New output name already exists'

def reason(k,text):reasons[k].append(text)
def appendnote(r,text):r['note']=r.get('note','')+' '+text

# The reviewed box has a different visible SKU and is explicitly excluded, not relabelled into main.
removed={'h5b04-166-i01':{'reason':'Wrong main truth: visible i7-13700K / UNLOCKED, not i7-13700. User explicitly requested removal.','visualLabel':'i7-13700K'}}
reason('h5b04-166-i01',removed['h5b04-166-i01']['reason'])
rows=[r for r in rows if r['id'] not in removed]

# Merge probable same photographer across two public profiles, including all sibling views.
source_old={'kleinanzeigen.de:public-owner:39735328b3d8cf42','kleinanzeigen.de:public-owner:dc3333481ad37b29'}
source_new='kleinanzeigen.de:review-merged-owner:39735328+dc333348'
source_affected=[]
for r in rows:
 if r['sourceGroup'] in source_old:
  r['sourceGroupV1']=r['sourceGroup'];r['sourceGroup']=source_new
  r['sourceGroupEvidence']='Conservative merge per Claude#269 and independent visual review: same black foam and blue cardboard holder across two owner profiles.'
  appendnote(r,'Source group merged conservatively across owner39735328 and dc333348; same photographic fixture, original photographer not proven.')
  source_affected.append(r['id']);reason(r['id'],'Merge probable common photographer/source group.')

# R5-4500 closeups:218 has no visible serial; do not invent a different CPU or copy220 serial into218.
unit_new='possible-same-unit:R5-4500:h5b05-218+220'
unit_old={old[k]['unitGroup'] for k in ['h5b05-218-i02','h5b05-220-i02']}
unit_affected=[]
for r in rows:
 if r['unitGroup'] in unit_old:
  r['unitGroupV1']=r['unitGroup'];r['unitGroup']=unit_new;r['dedup']['unitGroup']=unit_new
  r['unitGroupingBasis']='Conservative possible-same-unit merge;218 serial outside frame; separate physical identity cannot be established.'
  r['samePhysicalUnitConfirmed']=False
  appendnote(r,'Grouped with218/220 as possibly the same R5-4500 CPU; no proof of distinct units. Only220 has recorded serial9MJ3635W40276.')
  unit_affected.append(r['id']);reason(r['id'],'Conservative same-unit merge of218/220; serial not propagated into218.')

# Correct definite transcription and mark an ambiguous character without retaining a certain FPO assertion.
r=byid['h5b03-056-i01'];r['reading']['opn']='YD3200C5M4MFH';r['opn']='YD3200C5M4MFH'
appendnote(r,'Human transcription corrected per Claude review: OPN YD3200C5M4MFH.')
reason(r['id'],'Correct OPN transcription MFI to MFH.')
ambiguous_old=old['h5b03-123-i01']['unitGroup'];ambiguous_new='uncertain-fpo:i9-14900KF:h5b03-123'
for r in rows:
 if r['unitGroup']==ambiguous_old:
  r['unitGroupV1']=r['unitGroup'];r['unitGroup']=ambiguous_new;r['dedup']['unitGroup']=ambiguous_new
  r['unitGroupingBasis']='Same source gallery/sibling views; FPO third character uncertain, not a confirmed exact FPO.'
  reason(r['id'],'Keep123 siblings grouped; replace falsely certain FPO-based group name with uncertain identity group.')
r=byid['h5b03-123-i01'];r['reading']['fpo']='L4?1F886';r['reading']['fpoTentative']='L441F886'
r['reading']['fpoCertain']=False;r['reading']['fpoUncertainCharacterPositions1Based']=[3]
r['fpo']='L4?1F886';r['fpoCertain']=False;r['fpoUncertainCharacterPositions1Based']=[3]
appendnote(r,'FPO L4?1F886: third character uncertain; previous L441F886 is only a tentative transcription.')
reason(r['id'],'Mark FPO third character uncertain in both top-level and reading fields.')
r=byid['h5b03-082-i01'];assert r['label'] in {q['label'] for q in protocol['labelQuotas']}
r['note']='Physical CPU through holder window: R9-9950X3D2 / Dual Edition is within the114 supported labels. Trailing2 is faint; retain as reviewBorderline and report separately. Search hint R9-9950X3D differs from the visually reviewed label.'
r['environmentNote']='Physical CPU through holder window; R9-9950X3D2 is supported, trailing2 faint.'
reason(r['id'],'Correct supported-label note; retain visual uncertainty/borderline.')

# Three challenge truths are readable. Keep fixed label/category quotas; only225F has a vacant bare slot.
truths={'h5b05-062-i01':{'label':'Ultra 5 225F','sSpec':'SRQD2','fpo':'L504F090'},'h5b03-138-i01':{'label':'i5-13600K','sSpec':'SRMBD','fpo':'X309H216'},'h5b03-002-i01':{'label':'Ultra 9 285K','sSpec':'SRQD5','fpo':'L510H048'}}
reference_docs=[]
for p in [c.RUN/'documentary-identities.json',Path(c.read(c.RUN/'baseline.json')['formalPlan']),c.H4/'selection.json',c.H4/'claude-review.json',c.H4/'review-notes.json']:
 if p.exists():reference_docs.append((str(p),p.read_text('utf-8-sig').upper()))
for p in (c.REPO/'reports').rglob('*.json'):
 reference_docs.append((str(p),p.read_text('utf-8-sig').upper()))
pool=c.read(c.RUN/'pool-audit-05.json');identity_pool=[(x['id'],json.dumps(x.get('reading',{})).upper()) for x in pool]
audit_previous=c.read(c.RUN/'preselection-v002-audit.json');checks=[];promoted=[]
for k,t in truths.items():
 r=byid[k];fp=t['fpo'];knownhits=[path for path,txt in reference_docs if fp in txt]
 candidatehits=[i for i,txt in identity_pool if i!=k and fp in txt]
 selectedhits=[x['id'] for x in rows if x['id']!=k and (fp==x.get('fpo') or fp==x.get('reading',{}).get('fpo'))]
 key=(t['label'],r['category']);actual=sum(x['stratum']=='main' and (x['label'],x['category'])==key for x in rows)
 exact_unit='identity:'+t['label']+':fpo:'+fp
 unitcount=sum(x['id']!=k and x['unitGroup']==exact_unit for x in rows)
 main=[x for x in rows if x['stratum']=='main'];srcct=Counter(x['sourceGroup'] for x in main);prospective_count=len(main)+1
 source_ok=all((v+(g==r['sourceGroup']))/prospective_count<=.1 for g,v in srcct.items()) and (srcct[r['sourceGroup']]+1)/prospective_count<=.1
 fingerprints_ok=k not in audit_previous['allDownloadsReferenceHits'] and not any(p['a']==k and p['b'] in {x['id'] for x in rows if x['id']!=k} or p['b']==k and p['a'] in {x['id'] for x in rows if x['id']!=k} for p in audit_previous['allDownloadsPhotoPairs'])
 ck={'id':k,'visualTruth':t,'referenceDocumentIdentityHits':knownhits,'otherCandidateReadingIdentityHits':candidatehits,'otherSelectedIdentityHits':selectedhits,'unitCountBeforeAddition':unitcount,'sameUnitMaximumPassed':unitcount<2,'sourceCapPassed':source_ok,'sourceCountIfPromoted':srcct[r['sourceGroup']]+1,'prospectiveMainCount':prospective_count,'fingerprintReferenceAndSelectedPassed':fingerprints_ok,'fixedQuotaTarget':quota[key],'fixedQuotaActualBefore':actual,'fixedQuotaAvailable':actual<quota[key],'identityLimit':'No recorded identity collision; incomplete old identities prevent proof of physical independence.'}
 allow=not(knownhits or candidatehits or selectedhits) and unitcount<2 and source_ok and fingerprints_ok and actual<quota[key]
 if allow:
  r.update({'label':t['label'],'visualLabel':t['label'],'legibility':'legible','stratum':'main','unitGroup':exact_unit,'fpo':fp,'sSpec':t['sSpec'],'reading':{'model':t['label'],'sSpec':t['sSpec'],'fpo':fp},'storedPathStratum':'notLegibleSupportedCpu','pathReflectsPreviousVersion':True,'labelFromFolderMustNotBeUsed':True,'needsClaudeReclassificationCheck':True})
  r['dedup']['unitGroup']=exact_unit;r.pop('expectedAction',None)
  r['environmentNote']='Physical CPU on pale wood; human native-size review reads complete225F suffix,SRQD2,L504F090.'
  r['note']='Reclassified from challenge after Claude#269 and Codex native-size human review. Ultra5 225F / SRQD2 / L504F090. Identity/source/fingerprint checks passed and fixed bare quota has room. Original physical path retained unchanged.'
  r['queryHintDiffersFromVisualLabel']=r.get('collectionQueryLabel')!=t['label']
  promoted.append(k);ck['decision']='promote-to-main';reason(k,'Remove false notLegible truth; promote with human225F reading after fingerprint/identity/source/quota checks.')
 else:
  ck['decision']='remove-from-selection';ck['reason']='Readable photo cannot remain an abstain truth; fixed exact label/category quota already filled.' if actual>=quota[key] else 'Promotion checks did not all pass.'
  removed[k]={'reason':ck['reason'],'visualLabel':t['label'],'correctedReading':t};reason(k,ck['reason'])
 checks.append(ck)
rows=[r for r in rows if r['id'] not in removed]

# Attach the exact human review disposition without claiming Claude approved the new version.
for r in rows:
 q=rv[r['id']];r['claudeReviewRecord']=str(c.RUN/'claude-review.json');r['claudeVerdict']=q['decision']
 r['claudeReviewStatus']='reviewed-borderline' if q['decision']=='borderline' else ('reviewed-reclassified-pending-main-confirmation' if r['id'] in promoted else 'reviewed-pass')
 r['reviewBorderline']=q['decision']=='borderline';r['reviewBorderlineReason']=q['note'] if r['reviewBorderline'] else None
 r['evaluationBucket']=('main' if r['stratum']=='main' else 'challenge')+('-borderline' if r['reviewBorderline'] else '-core')
 r['frozen']=False;r['eligibleForModelRun']=False;r['recognitionExecuted']=False;r['trainingExecuted']=False
 if r['reviewBorderline']:reason(r['id'],'Retain borderline with exact Claude reason and a separate evaluation bucket.')
main=[x for x in rows if x['stratum']=='main'];challenge=[x for x in rows if x['stratum']!='main']
main_groups={x['unitGroup'] for x in main};shared=[]
for r in challenge:
 r['sharedUnitWithMain']=r['unitGroup'] in main_groups
 r['sharedUnitMainIds']=[x['id'] for x in main if x['unitGroup']==r['unitGroup']]
 if r['sharedUnitWithMain']:shared.append(r['id']);reason(r['id'],'Mark challenge view as sharing unit with main; not an additional independent unit.')
assert len(shared)==12
assert len({x['path'] for x in rows})==len(rows)
assert max(Counter(x['unitGroup'] for x in rows).values())<=2
assert sum(x['reviewBorderline'] for x in main)==4 and sum(x['reviewBorderline'] for x in challenge)==4
assert all(x['path']==old[x['id']]['path'] and x['sha256']==old[x['id']]['sha256'] for x in rows)
assert max(Counter(x['label'] for x in main).values())<=6
for x in rows:assert c.sha(x['path'])==x['sha256']

def summary(rs):
 return {'images':len(rs),'unitGroups':len({x['unitGroup'] for x in rs}),'borderline':sum(x['reviewBorderline'] for x in rs),'core':sum(not x['reviewBorderline'] for x in rs),'sourceGroups':len({x['sourceGroup'] for x in rs}),'byCategory':dict(Counter(x['category'] for x in rs)),'byStratum':dict(Counter(x['stratum'] for x in rs)),'kleinanzeigen':sum(x['sourceDomain']=='kleinanzeigen.de' for x in rs),'otherDomains':sum(x['sourceDomain']!='kleinanzeigen.de' for x in rs)}
stats={'selected':len(rows),'main':summary(main),'challenge':summary(challenge),'allUnitGroups':len({x['unitGroup'] for x in rows}),'sharedChallengeUnitGroupsWithMain':len({x['unitGroup'] for x in challenge}&main_groups),'sharedChallengeImagesWithMain':len(shared),'mainLabels':len({x['label'] for x in main}),'mainMissing':300-len(main),'challengeMissing':100-len(challenge)}
sources={}
for name,rs in [('main',main),('challenge',challenge)]:
 counts=Counter(x['sourceGroup'] for x in rs);assert all(n/len(rs)<=.1 for n in counts.values())
 sources[name]={'images':len(rs),'unitGroups':len({x['unitGroup'] for x in rs}),'largestSourceCount':max(counts.values()),'actualTenPercentCap':len(rs)//10,'sourceGroups':[{'sourceGroup':k,'count':v,'fraction':v/len(rs),'ids':[x['id'] for x in rs if x['sourceGroup']==k]} for k,v in counts.most_common()],'byDomain':dict(Counter(x['sourceDomain'] for x in rs))}
counts=Counter((x['label'],x['category']) for x in main);quotas=[]
for q in protocol['labelQuotas']:
 nr={'label':q['label']}
 for cat in ['散片','盒裝']:
  n=counts[q['label'],cat];assert n<=q[cat]
  nr[cat]={'target':q[cat],'actual':n,'unitGroups':len({x['unitGroup'] for x in main if x['label']==q['label'] and x['category']==cat}),'missing':q[cat]-n}
 quotas.append(nr)
assert next(x for x in quotas if x['label']=='i7-13700')['盒裝']['missing']==1

# Exhaustive recursive per-field differences plus ordered removals; no silent row replacement.
def fielddiff(a,b,prefix=''):
 out=[]
 for k in sorted(set(a)|set(b)):
  key=prefix+'.'+k if prefix else k
  if k not in a:out.append({'field':key,'change':'added','after':b[k]})
  elif k not in b:out.append({'field':key,'change':'removed','before':a[k]})
  elif isinstance(a[k],dict) and isinstance(b[k],dict):out+=fielddiff(a[k],b[k],key)
  elif a[k]!=b[k]:out.append({'field':key,'change':'modified','before':a[k],'after':b[k]})
 return out
new={x['id']:x for x in rows};changes=[]
for k,a in old.items():
 if k not in new:changes.append({'id':k,'change':'removed','reason':removed[k],'before':a})
 else:
  d=fielddiff(a,new[k])
  if d:changes.append({'id':k,'change':'modified','reasons':reasons[k] or ['Add human review status and explicit evaluation metadata.'],'fields':d})
rejected=copy.deepcopy(c.read(c.RUN/'rejected.json'))
for k,v in removed.items():rejected.append({'id':k,'path':old[k]['path'],'sha256':old[k]['sha256'],'sourceUrl':old[k]['sourceUrl'],'reasons':[{'type':'claude269-authorized-selection-v2-removal',**v}],'filePreserved':True})

c.save(c.RUN/'dedup-audit-v2.json',{'previousFingerprintAudit':str(c.RUN/'preselection-v002-audit.json'),'previousFingerprintAuditSha256':c.sha(c.RUN/'preselection-v002-audit.json'),'imageBytesUnchanged':True,'reclassificationChecks':checks,'sourceMerges':[{'oldGroups':sorted(source_old),'newGroup':source_new,'affectedIds':source_affected,'basis':'Possible same photographer; identical fixture.'}],'unitMerges':[{'oldGroups':sorted(unit_old),'newGroup':unit_new,'affectedIds':unit_affected,'basis':'Cannot prove218 and220 different physical R5-4500 CPUs; do not propagate serial to218.'}],'uncertainFpoGroup':{'before':ambiguous_old,'after':ambiguous_new,'uncertainFpo':'L4?1F886','uncertainCharacterPositions1Based':[3]},'sharedUnitWithMainIds':shared,'recognitionExecuted':False})
c.save(c.RUN/'quota-report-v2.json',{'version':2,'fixedProtocol':str(c.RUN/'protocol.json'),'stats':stats,'byLabel':quotas,'mainTarget':300,'challengeTarget':100,'challengeQuotas':protocol['challengeQuotas'],'noQuotaRedistribution':True})
c.save(c.RUN/'missing-by-label-v2.json',[x for x in quotas if x['散片']['missing']+x['盒裝']['missing']])
c.save(c.RUN/'source-report-v2.json',{'groups':sources,'mergedOwnerGroup':source_new,'sourceIndependenceNotProven':True,'requiredReporting':['per-source-group','Kleinanzeigen versus other domains','borderline separately','per-unit with shared main/challenge views collapsed']})
c.save(c.RUN/'rejected-v2.json',rejected)
c.save(c.RUN/'selection-diff-v1-v2.json',{'oldSelection':str(c.RUN/'selection.json'),'oldSha256':c.sha(c.RUN/'selection.json'),'newSelection':str(c.RUN/'selection-v2.json'),'removedIds':list(removed),'promotedIds':promoted,'addedImageIds':[],'imageFilesCopiedMovedEditedDeleted':0,'retainedOrderIsV1Order':True,'itemDifferences':changes,'statsV1':v1['stats'],'statsV2':stats})
v2=copy.deepcopy(v1)
v2.update({'version':2,'status':'review-corrections-applied-partial-quota-pending-freeze-decision','supersedes':str(c.RUN/'selection.json'),'supersedesSha256':c.sha(c.RUN/'selection.json'),'reviewRecord':str(c.RUN/'claude-review.json'),'reviewRecordSha256':c.sha(c.RUN/'claude-review.json'),'reviewBridgeMessage':269,'items':rows,'stats':stats,'quotas':quotas,'missingByLabelPath':str(c.RUN/'missing-by-label-v2.json'),'rejectedPath':str(c.RUN/'rejected-v2.json'),'dedupAuditPath':str(c.RUN/'dedup-audit-v2.json'),'sourceReportPath':str(c.RUN/'source-report-v2.json'),'protectedDiffPath':str(c.RUN/'protected-diff-v2.json'),'diffFromV1Path':str(c.RUN/'selection-diff-v1-v2.json'),'scoringPolicy':{'requiredSeparateReports':['main-core','main-borderline','challenge-core','challenge-borderline','per-source-group','Kleinanzeigen/other','per-unit'],'sharedChallengeImagesWithMain':12,'doNotCountSharedViewsAsNewUnits':True,'noEvaluationExecuted':True},'frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'recognitionExecuted':False})
v2['limitations']=[x if not x.startswith('Main target is short by') else 'Main target is short by124:61 bare and63 boxed; challenge is short by3. This273-photo revision is a partial-quota review handoff, not a completed400-photo set.' for x in v2['limitations']]
c.save(c.RUN/'selection-v2.json',v2)

# Check every preexisting protected file, including all v1 reports/downloads and physical copies.
before=c.read(c.RUN/'protected-before-v2.json')
def hashpath(k):return k,c.sha(k) if Path(k).is_file() else None
with ThreadPoolExecutor(max_workers=4) as ex:after=dict(ex.map(hashpath,before))
diff=[{'path':k,'beforeSha256':v,'afterSha256':after[k]} for k,v in before.items() if v!=after[k]]
c.save(c.RUN/'protected-after-v2.json',after)
c.save(c.RUN/'protected-diff-v2.json',{'checked':len(before),'changedCount':len(diff),'changes':diff,'allPreexistingCollectionFilesAndPhotosIncluded':True})
assert not diff,'Protected files changed; do not claim successful preservation'
check={'selectionPath':str(c.RUN/'selection-v2.json'),'selectionSha256':c.sha(c.RUN/'selection-v2.json'),'stats':stats,'v1Unchanged':c.sha(c.RUN/'selection.json')==review['selectionSha256'],'allRetainedImageHashesVerified':True,'retainedImagePathsUnchanged':True,'maxPerUnit':max(Counter(x['unitGroup'] for x in rows).values()),'fixedLabelCategoryQuotasPassed':True,'sourceCapsPassed':True,'borderlineMain':4,'borderlineChallenge':4,'sharedChallengeViews':12,'protectedFilesChecked':len(before),'protectedChangedCount':len(diff),'frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False,'trainingExecuted':False}
c.save(c.RUN/'revision-checks-v2.json',check)
text='''# Holdout5 selection v2 revision

Only metadata/reports were revised per user authorization and Claude#269. Every preexisting file, including selection.json, claude-review.json, all downloads and276 original copies, was preserved. No image was moved, copied, renamed, edited or deleted. No OCR/recognition/model/training was run. frozen=false and eligibleForModelRun=false.

Main: '''+str(len(main))+' images / '+str(stats['main']['unitGroups'])+''' unit groups; challenge: '''+str(len(challenge))+' images / '+str(stats['challenge']['unitGroups'])+''' groups. Main includes4 borderline and challenge includes4 borderline, all with exact Claude reasons and separate evaluationBucket. Challenge has37 notLegible,30 unsupported,30 nonCPU.12 challenge images share units with main and explicitly carry sharedUnitWithMain=true. All-source provisional union is250 groups, not250 verified CPU units.

Removed h5b04-166-i01 (actual13700K, incorrectly labelled13700). i7-13700 boxed missing=1. Promoted h5b05-062-i01 to Ultra5 225F main after fingerprint/identity/source checks and an available fixed bare quota. Removed h5b03-138-i01 and h5b03-002-i01: readable, but their exact main label/category quotas were already filled; no existing photo replaced. Corrected readings are preserved in rejected-v2.json. All physical paths remain unchanged, so the promoted row still resides in its historical challenge folder; use selection-v2.json strata, never folder names.

Merged owner39735328/dc333348 by common black foam and blue holder. Merged218/220 R5-4500 into one possible-same-unit group;218 has no serial,220 serial remains its own reading. No assertion that the CPUs are proved identical or distinct. Renamed123 sibling unit group to an uncertain FPO/source-gallery group; FPO=L4?1F886, third character explicitly uncertain, old reading retained only as tentative.

Corrected056 OPN to YD3200C5M4MFH and082 note to supported R9-9950X3D2. Full recursive per-field before/after differences for all rows are in selection-diff-v1-v2.json. Recomputed quota/source/group statistics are versioned. Source cap is checked against actual main/challenge counts after merges, and Kleinanzeigen versus other domains must be reported separately. Identity/source independence is still limited by missing old serials/provenance.

Protected comparison: '''+str(len(before))+''' preexisting files;0 changes. Selection SHA256: '''+check['selectionSha256']+'''.
'''
with (c.RUN/'collection-report-v2.md').open('x',encoding='utf-8') as f:f.write(text)
print(json.dumps(check,ensure_ascii=False),flush=True)
