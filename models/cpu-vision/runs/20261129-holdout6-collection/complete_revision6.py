"""Finish append-only revision reports after earlier files were safely preserved."""
import collect6 as c
from pathlib import Path
from collections import Counter
s=c.read(c.RUN/'selection-v2.json');a=s['items'];stats=s['stats'];checks=[]
for x in a:
 h,t=c.fp(x['path']);assert h['sha256']==x['sha256']==c.sha(x['cachePath'])
 assert h['pixelHash']==x['pixelHash'] and h['dHash']==x['dHash']
 assert x['nativeInspected'] and x['humanReviewed']
 assert not x['dedup']['matches'] and not x['dedup']['identityMatches']
 checks.append({'id':x['id'],'path':x['path'],'sha256':x['sha256'],'originalBytesMatch':True,'pixelHashMatch':True,'dHashMatch':True})
actual=Counter(x['evaluationBucket'] for x in a);assert dict(actual)==stats['buckets']
assert actual['main-core']==100 and all(actual['challenge-'+z]==30 for z in ['nonCpu','notLegibleSupportedCpu','unsupportedCpu'])
assert len(a)==199 and stats['allUnitGroups']==len({x['unitGroup'] for x in a})
assert stats['challenge']['unitGroups']==len({x['unitGroup'] for x in a if x['stratum']!='main'})
assert not s['frozen'] and not s['eligibleForModelRun']
p=c.read(c.RUN/'protected-diff-v2.json');assert p['globalDifferenceCount']==4 and p['oldImageChanges']==p['existingRunChanges']==p['collectionAuthoredProtectedChanges']==0
for x in p['differences']:assert c.sha(x['path'])==x['after']
old=c.read(c.RUN/'selection.json');inactive=[{'id':x['id'],'path':x['path'],'sha256':x['sha256'],'status':'preserved-image-not-in-current-selection'} for x in old['items'] if x['id'] not in {x['id'] for x in a}]
assert len(inactive)==2
for x in inactive:assert c.sha(x['path'])==x['sha256']
physical=[x for x in c.DEST.rglob('*') if x.is_file()];assert len(physical)==201
c.save(c.RUN/'stats-v2.json',stats)
c.save(c.RUN/'final-checks-v2.json',{'selectionPath':str(c.RUN/'selection-v2.json'),'selectionSha256':c.sha(c.RUN/'selection-v2.json'),'selectedCopyCount':len(a),'collectionImageFiles':len(physical),'preservedInactiveImages':inactive,'copyChecks':checks,'allCopiesOriginalBytesVerified':True,'allNativeHumanReviewed':True,'maxSourceGroup':max(Counter(x['sourceGroup'] for x in a).values()),'maxUnitGroup':max(Counter(x['unitGroup'] for x in a).values()),'allEvaluationBucketsSet':True,'noInference':True,'noTraining':True,'frozen':False,'eligibleForModelRun':False,'globalProtectedChanges':4,'collectionAuthoredProtectedChanges':0,'oldImageChanges':0,'oldRunChanges':0})
text=f'''Holdout6 current review candidate: selection-v2.json
SHA256: {c.sha(c.RUN/'selection-v2.json')}
Supersedes selection.json; both are preserved and neither is frozen.

Main:100 core (51 bare/49 boxed;66 labels;98 conservative unit groups),
plus7 borderline. Challenge:90 core (30 nonCpu,30 unreadable-supported,
30 unsupported),plus2 borderline. Total199 selected photos,
{stats['allUnitGroups']} groups including non-CPU objects;17 challenge views
share main units. SourceGroup and unit maximum2 across every bucket.
Main platform mix:Kleinanzeigen86/other14; this is a concentration limitation.
Reuse:76 expressly authorized never-evaluated H5-pool photos;123 fresh photos.
114 supported labels,66 represented in core;48 labels have no core photo.
The main100-photo target is fulfilled; historical170-photo per-label slots
remain in missing-by-label-v2 only as priority context, not an additional target.

Human correction only:047-i01 glare moved to borderline;089-i01 faint full
7600X is not an unreadable-negative and was excluded under the main model cap.
023-i01 nonCPU excluded because another same-listing view matches an old
reference. Two native-reviewed CPU undersides and another native-reviewed
nonCPU replaced these slots. Main-core IDs did not change.
See selection-diff-v1-v2.json for exact changes. Two removed photos remain
untouched in the collection directory:201 physical files,199 selected.

22013 readable reference paths/16774 unique SHA;0 unresolved local references.
One archived truncated old JPEG is untouched; a complete same-URL reference
was verified by exact original-byte prefix. Both original SHA and listing
remain blocked. Selected non-exempt historical fingerprint hits0;
documented identity hits0;selected mutual-photo hits0.
76 authorized H5 exact self-SHA matches are disclosed, not called zero.
Canonical source aliases and same-listing/unit inheritance are checked.
Missing historical serial/source records prevent proof of physical independence.
Development isolation:938 path/SHA records checked,0 selected overlaps;
no predictions were inspected. No OCR/classifier/Gemma/model/training run.

All199 selected original-byte copies match SHA,pixelHash,dHash.
Protected inventory26289:old image changes0,existing run-file changes0;
4 external code/config changes attributed to Claude#288,collection-authored0.
They were retained,not restored or concealed. No file was deleted/overwritten.

frozen=false;eligibleForModelRun=false. Claude human review required.
Freezing/evaluation still require the user's decision.50–60% correct-hit
rate is an acceptance goal,not an observed score or selection criterion.
Core/borderline/challenge,per-unit/per-SKU macro and sources must be reported
separately;100 independent observations give roughly±10pp95% uncertainty
near50%,and clustered units/sources require group-aware uncertainty.
'''
with (c.RUN/'collection-report-v2.md').open('x',encoding='utf-8') as f:f.write(text)
package={'currentSelection':str(c.RUN/'selection-v2.json'),'sha256':c.sha(c.RUN/'selection-v2.json'),'supersededSelection':str(c.RUN/'selection.json'),'stats':stats,'reports':{n:{'path':str(c.RUN/n),'sha256':c.sha(c.RUN/n)} for n in ['stats-v2.json','missing-by-label-v2.json','rejected-v2.json','dedup-audit-v2.json','candidate-audit-final-v5.json','source-report-v2.json','selection-diff-v1-v2.json','protected-diff-v2.json','final-checks-v2.json','isolation-final-v2.json','collection-report-v2.md']},'frozen':False,'eligibleForModelRun':False,'reviewStatus':'pending-Claude'}
c.save(c.RUN/'review-package.json',package)
print(c.json.dumps({'selection':package['currentSelection'],'sha256':package['sha256'],'stats':stats,'physicalImages':201,'inactivePreserved':2,'protected':{k:p[k] for k in ['compared','globalDifferenceCount','oldImageFiles','oldImageChanges','existingRunFiles','existingRunChanges','collectionAuthoredProtectedChanges']}},ensure_ascii=False),flush=True)
