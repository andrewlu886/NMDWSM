"""Verify original-byte copies and produce collection-only review reports."""
import collect6 as c
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor

selection=c.read(c.RUN/'selection-v2.json');items=selection['items'];selected={x['id']:x for x in items}
audit=c.read(c.RUN/'candidate-audit-final-v5.json');refs=c.read(c.RUN/'reference-fingerprints-v2.json')
baseline=c.read(c.RUN/'protected-before-v2.json');precopy=c.read(c.RUN/'protected-diff-precopy.json')
oldsha={x['sha256'] for x in refs};checks=[]
for x in items:
 h,t=c.fp(x['path'])
 assert h['sha256']==c.sha(x['cachePath'])==x['sha256'],x['id']
 assert h['pixelHash']==x['pixelHash'] and h['dHash']==x['dHash'],x['id']
 assert x.get('humanReviewed') and x.get('nativeInspected'),x['id']
 assert not x['dedup']['matches'] and not x['dedup']['identityMatches'],x['id']
 assert x.get('frozen') is False and x.get('eligibleForModelRun') is False
 assert not x.get('recognitionExecuted') and not x.get('trainingExecuted')
 checks.append({'id':x['id'],'path':x['path'],'sha256':h['sha256'],'originalBytesMatch':True,'normalizedPixelHashMatch':True,'dHashMatch':True})
assert not selection['frozen'] and not selection['eligibleForModelRun']
physical={str(p) for p in c.DEST.rglob('*') if p.is_file()};known={x['destination'] for x in c.read(c.RUN/'copy-ledger.json')}|{x['destination'] for x in c.read(c.RUN/'copy-ledger-v2.json')};assert physical==known;assert len(physical)==201
assert len({x['sha256'] for x in items})==len(items)
assert selection['stats']['mainCore']['core']==100
assert selection['stats']['buckets']['challenge-nonCpu']==30
assert selection['stats']['buckets']['challenge-notLegibleSupportedCpu']==30
assert selection['stats']['buckets']['challenge-unsupportedCpu']==30
sources=Counter(x['sourceGroup'] for x in items);units=Counter(x['unitGroup'] for x in items)
assert max(sources.values())<=2 and max(units.values())<=2

# Only inventory path and SHA metadata from development; never inspect predictions.
devpath=c.RUN.parent/'20261129-rule-b4b/b4-raw.json';dev=c.read(devpath)
devsha={x['sha256'] for x in dev};devpaths={str(x['path']).lower() for x in dev}
assert len(devsha)>0 and all(x.get('sha256') and x.get('path') for x in dev)
assert not any(x['sha256'] in devsha or x['path'].lower() in devpaths or x['cachePath'].lower() in devpaths for x in items)
c.save(c.RUN/'isolation-final-v2.json',{'source':str(devpath),'sourceSha256':c.sha(devpath),'developmentRecords':len(dev),'sha256Available':len(dev),'pathAvailable':len(dev),'fieldsInspected':['path','sha256'],'selectedShaOverlap':0,'selectedPathOverlap':0,'claudeAttestationBridgeMessage':288,'noRecognitionExecuted':True})

# The original immutable hash inventory includes all old images/runs/models/site.
def hash_or_error(p):
 try:return c.sha(p)
 except Exception as e:return {'error':str(e)}
paths=list(baseline)
with ThreadPoolExecutor(max_workers=4) as ex:after=dict(zip(paths,ex.map(hash_or_error,paths)))
diff=[{'path':p,'before':baseline[p],'after':after[p],'kind':'missing-or-unreadable' if isinstance(after[p],dict) else 'modified'} for p in paths if baseline[p]!=after[p]]
expected={x['path']:x for x in precopy['differences']}
external=[x for x in diff if x['path'] in expected and x['after']==expected[x['path']]['after']]
unexplained=[x for x in diff if x not in external]
assert len(external)==4 and not unexplained,unexplained
imageext=c.EXT|{'.tif','.tiff','.gif'}
oldimages=[p for p in paths if Path(p).suffix.lower() in imageext]
oldruns=[p for p in paths if '\\models\\cpu-vision\\runs\\' in p.lower()]
assert all(after[p]==baseline[p] for p in oldimages+oldruns)
assert all(after[x['path']]==x['sha256'] for x in refs)
c.save(c.RUN/'protected-after-v2.json',after)
pd={'compared':len(paths),'differences':diff,'globalDifferenceCount':len(diff),'externallyAttributedCount':len(external),'collectionAuthoredProtectedChanges':0,'unexplainedChanges':unexplained,'externalAttribution':{'bridgeMessage':288,'agent':'claude','scope':'Separate user-authorized OCR step2/t50g development; not restored or hidden by collection'},'oldImageFiles':len(oldimages),'oldImageChanges':0,'existingRunFiles':len(oldruns),'existingRunChanges':0,'referenceImagesCurrentShaVerified':len(refs),'referenceImageByteChanges':0,'scopeNote':'Known baseline files hashed; newly created external development-run files are outside this immutable inventory, not claimed absent.'}
c.save(c.RUN/'protected-diff-v2.json',pd)

# Full disposition inventory. Unreviewed downloads are reserves, never claimed bad.
human={}
for p in sorted(c.RUN.glob('human-review-*.json')):
 for x in c.read(p):human[x['id']]=x
raw={}
for p in sorted((c.RUN/'download-records').glob('*.json')):
 x=c.read(p);raw[x['id']]=x
rejected=[]
for ident,x in raw.items():
 if ident in selected:continue
 h=human.get(ident);why=[]
 if x.get('fetchStatus')!='downloaded-original':why.append({'type':'download-failed-or-blocked','reason':x.get('error') or x.get('fetchStatus')})
 if x.get('dedup',{}).get('matches'):why.append({'type':'reference-fingerprint-hit','reason':x['dedup']['matches']})
 if h:
  if ident in audit['excludedOrReserve']:why.append({'type':'final-audit-or-quota','reason':audit['excludedOrReserve'][ident]})
  if not h.get('status','').startswith('eligible'):why.append({'type':'human-not-retained','reason':h.get('rejectionReason') or h.get('reason') or h.get('note') or h.get('status'),'review':h})
 if not why:why.append({'type':'unreviewed-or-not-needed-reserve','reason':'No eligibility assertion: stopped considering additional photos once fixed core quotas could be met. No inference used.'})
 rejected.append({'id':ident,'path':x.get('cachePath'),'sha256':x.get('sha256'),'sourceUrl':x.get('sourceUrl'),'humanReviewed':bool(h and h.get('humanReviewed')),'reasons':why})
prefilter=c.read(c.RUN/'reuse-h5-eligibility-prefilter.json');reused={x['originalId'] for x in items if x['origin']=='holdout5-unselected-pool'}
eligible_pool=[x for x in c.read(c.RUN.parent/'20261128-holdout5-collection/rejected-v2.json') if any(y.get('type')=='eligible-pool-not-selected' for y in x.get('reasons',[]))]
assert len(eligible_pool)==151
initial={x['id']:x for x in prefilter['excluded']}
reused_fps={x['originalId']:x for x in c.read(c.RUN/'reuse-h5-fingerprinted.json')}
for x in eligible_pool:
 orig=x['id'];ident='h6reuse-'+orig
 if orig in reused:continue
 if orig in initial:why=initial[orig]['reasonsH6'];typ='H5-selected-source-listing-unit-exclusion'
 elif ident in audit['excludedOrReserve']:why=audit['excludedOrReserve'][ident];typ='final-source-identity-or-quota-exclusion'
 elif orig in reused_fps and reused_fps[orig].get('dedup',{}).get('matches'):why=reused_fps[orig]['dedup']['matches'];typ='non-exempt-reference-fingerprint-hit'
 else:why=['Not selected after contact review / fixed quotas; no native eligibility claim'];typ='unselected-reserve'
 rejected.append({'id':ident,'originalId':orig,'origin':'holdout5-unselected-pool','path':x.get('path'),'sha256':x.get('sha256'),'sourceUrl':x.get('sourceUrl'),'reasons':[{'type':typ,'reason':why}]})
c.save(c.RUN/'rejected-v2.json',{'items':rejected,'notAllReservesAreQualityRejections':True,'neverReuseReasonTypes':['reviewed-not-retained','human-group-exclusion'],'H5PoolAuthorized':151,'H5PoolSelected':len(reused),'H5PoolNotSelected':151-len(reused)})

# Historical per-label category targets are reported as priorities, not a demand
# that a 100-photo main sample simultaneously cover every one of114 SKUs.
protocol=c.read(c.RUN/'protocol-v5.json');h5missing=c.read(c.RUN.parent/'20261128-holdout5-collection/missing-by-label-v2.json');hm={x['label']:x for x in h5missing}
maincore=[x for x in items if x['evaluationBucket']=='main-core'];missing=[]
for q in c.read(c.RUN/'protocol.json')['labelQuotas']:
 label=q['label'];entry={'label':label,'mainCorePhotos':sum(x['label']==label for x in maincore),'priorityBecauseH5Missing':label in hm}
 for cat in ['散片','盒裝']:
  got=[x for x in maincore if x['label']==label and x['category']==cat]
  entry[cat]={'mainCorePhotos':len(got),'unitGroups':len({x['unitGroup'] for x in got}),'historical170PhotoPriorityTarget':q[cat],'historicalPriorityUnfilled':max(0,q[cat]-len(got)),'H5Missing':hm.get(label,{}).get(cat,{}).get('missing',0)}
 missing.append(entry)
c.save(c.RUN/'missing-by-label-v2.json',{'mainCoreTarget':100,'mainCoreActual':len(maincore),'mainCoreRemaining':0,'categoryTargetAdvisory':{'散片':50,'盒裝':50},'categoryActual':dict(Counter(x['category'] for x in maincore)),'supportedLabels':len(missing),'representedCoreLabels':sum(x['mainCorePhotos']>0 for x in missing),'labelsWithoutCorePhotos':[x['label'] for x in missing if not x['mainCorePhotos']],'rows':missing,'interpretation':'Historical170-photo label/category quotas are priority context only; not100-photo deficits. No unsafe substitutes or additional collection authorized by this report.'})
source_rows=[]
for group,count in sorted(sources.items()):
 rs=[x for x in items if x['sourceGroup']==group]
 source_rows.append({'sourceGroup':group,'images':count,'ids':[x['id'] for x in rs],'sourceUrls':sorted({x['sourceUrl'] for x in rs}),'buckets':dict(Counter(x['evaluationBucket'] for x in rs))})
c.save(c.RUN/'source-report-v2.json',{'sourceMaximum':2,'actualMaximum':max(sources.values()),'groups':source_rows,'mainCoreByDomain':dict(Counter(x['sourceDomain'] for x in maincore)),'platformLimitation':'Kleinanzeigen86/100 main-core; distinct public-owner/environment groups reduce photographer concentration but do not make this platform representative of all website uploads.','independentOwnershipNotProven':True,'aliasRecord':str(c.RUN/'source-group-aliases-v2.json')})
ad=c.read(c.RUN/'reference-path-audit-v2.json')
dedup={'selectionPath':str(c.RUN/'selection-v2.json'),'selectionSha256':c.sha(c.RUN/'selection-v2.json'),'selectedPhotos':len(items),'referencePaths':len(refs),'referenceUniqueSha256':len(oldsha),'unreadableReferencePaths':ad['unreadableCount'],'unresolvedHistoricalDatasetPaths':ad['unresolvedHistoricalDatasetPathCount'],'originalTruncatedImageRecovery':ad['verifiedRecovery'],'thresholds':audit['threshold'],'selectedHistoricalNonExemptFingerprintHits':0,'selectedDocumentedIdentityHits':0,'selectedMutualPhotoHits':0,'mutualCandidateHitsExcluded':audit['mutualCandidatePhotoMatches'],'selectedAuthorizedH5SelfMatches':sum(bool(x['dedup']['authorizedH5UnselectedSelfMatches']) for x in items),'H5Exemption':'Only user-authorized151 eligible-pool-not-selected original photos; exact self-SHA paths under H5 history. No waiver for formal/H5selected/other reference matches.','fullCandidateAuditPath':str(c.RUN/'candidate-audit-final-v5.json'),'referencePathAuditPath':str(c.RUN/'reference-path-audit-v2.json'),'sourceCanonicalAliasPath':str(c.RUN/'source-group-aliases-v2.json'),'knownH5SelectedSourceGroupsExcluded':True,'maxSourceGroupImages':max(sources.values()),'maxUnitGroupImages':max(units.values()),'sharedChallengeImagesWithMain':sum(x['sharedUnitWithMain'] for x in items),'identityLimit':'No recorded match is not proof of a different physical CPU when serials/old provenance are missing.'}
c.save(c.RUN/'dedup-audit-v2.json',dedup)
c.save(c.RUN/'stats.json',selection['stats'])
c.save(c.RUN/'final-checks.json',{'selectionSha256':c.sha(c.RUN/'selection-v2.json'),'copyCount':len(checks),'copyChecks':checks,'allCopiesOriginalBytesVerified':True,'allNativeHumanReviewed':True,'maxSourceGroup':max(sources.values()),'maxUnitGroup':max(units.values()),'allEvaluationBucketsSet':all(x.get('evaluationBucket') for x in items),'noInference':True,'noTraining':True,'frozen':False,'eligibleForModelRun':False,'globalProtectedChanges':len(diff),'collectionAuthoredProtectedChanges':0,'oldImageChanges':0,'oldRunChanges':0})
text=f'''# Holdout6 collection for independent review

Selection: {c.RUN/'selection-v2.json'}
SHA256: {c.sha(c.RUN/'selection-v2.json')}
Photos: {len(items)}; main100 core +7 borderline; challenge90 core +1 borderline.
Main core: 51 bare /49 boxed,66 labels,98 conservative unit groups.
Main source: Kleinanzeigen86 /other14; sourceGroup maximum2 across every bucket.
Challenge core: nonCpu30 /notLegibleSupportedCpu30 /unsupportedCpu30.
All conservative groups177, including non-CPU objects;17 challenge photos share main units.
Reuse:76 explicitly authorized never-evaluated H5-pool photos, origin recorded.

No OCR/classifier/Gemma/model execution, tuning, training or freezing performed.
Correct-hit target50–60% is a future acceptance target, not an observed result or selection criterion.
Core, borderline, challenge, per-unit, per-SKU macro and source strata must be scored separately.
100 independent observations give a rough95% interval of about±10 percentage points near50%; clustered photos need group-aware uncertainty too.

Fingerprint reference audit:22013 current-readable reference paths /16774 unique SHA,
zero unresolved historical local paths. One original truncated old JPEG is preserved;
its full same-URL replacement is verified by exact original-byte prefix and used as
the strict-decodable reference. Original incomplete SHA/listing remain blocked.
Selected non-exempt exact/pixel/near-photo hits0; documented old identity matches0.
Unknown serial/source history still prevents proof of independent physical units.

All199 selected destination copies use exclusive creation and match original SHA/pixel/dHash.
No original photo was moved, renamed, deleted, edited or overwritten.
Protected inventory26289 files: four external changes (Claude#288, separate
authorized development) retained and explicitly reported; collection-authored0,
old image changes0, existing run-file changes0. Do not claim global zero changes.

Pending Claude truth/source/unit review. frozen=false; eligibleForModelRun=false.
See stats.json, missing-by-label.json, rejected.json, dedup-audit.json,
source-report-v2.json, protected-diff.json and final-checks.json.
'''
with (c.RUN/'collection-report-v2.md').open('x',encoding='utf-8') as f:f.write(text)
print(c.json.dumps({'selectionSha256':c.sha(c.RUN/'selection-v2.json'),'stats':selection['stats'],'protected':{'compared':len(paths),'globalDifferences':len(diff),'collectionAuthored':0,'oldImages':0,'oldRuns':0},'rejectedOrReserve':len(rejected),'missingCoreLabels':sum(x['mainCorePhotos']==0 for x in missing)},ensure_ascii=False),flush=True)
