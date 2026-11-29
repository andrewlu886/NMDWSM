"""Copy selected original bytes exclusively, then audit protected files. No models."""
import collect5 as c
from finalize5 import records
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter,defaultdict
import json,shutil,hashlib

p=c.read(c.RUN/'preselection-v002.json'); audit=c.read(c.RUN/'preselection-v002-audit.json');rec=records()
assert not (c.RUN/'selection.json').exists()
assert not c.DEST.exists(),'Destination exists; do not overwrite or mix prior files'
items=[];ledger=[];paths=[]
for r in p['selected']:
 label=r['label'] or '型號不可讀';cat=r.get('category') or '未定'
 base=c.DEST if r['stratum']=='main' else c.DEST/'_challenge'/r['stratum']
 dst=base/label/cat/(r['id']+'_'+r['sha256'][:10]+Path(r['cachePath']).suffix)
 assert not dst.exists(),str(dst)
 paths.append((r,dst))
assert len({str(x) for _,x in paths})==len(paths)
assert not any(x['stratum']=='main' and x['legibility']!='legible' for x,_ in paths)
assert max(Counter(x['unitGroup'] for x,_ in paths).values())<=2
assert max(Counter(x['label'] for x,_ in paths if x['label']).values())<=6
# Review receipts and original bytes are already fingerprinted; verify before any copy.
for r,dst in paths:assert c.sha(r['cachePath'])==r['sha256'],r['id']
for r,dst in paths:
 dst.parent.mkdir(parents=True,exist_ok=True)
 with Path(r['cachePath']).open('rb') as src,dst.open('xb') as out:shutil.copyfileobj(src,out)
 h=c.sha(dst);assert h==r['sha256'],r['id']
 ledger.append({'id':r['id'],'source':r['cachePath'],'destination':str(dst),'sha256':h,'exclusiveCreate':True,'reencoded':False,'bytes':dst.stat().st_size})
 reading=r.get('reading',{});hint=rec[r['id']].get('label')
 note=r.get('environmentNote','')
 if hint and r['label'] and hint!=r['label']:note+=' Search/page label hint '+hint+' differs from visible '+r['label']+'; visual reading governs.'
 x={k:v for k,v in r.items() if k not in {'reviewAudit','priority'}}
 x.update({'path':str(dst),'cachePath':r['cachePath'],'collectionQueryLabel':hint,'queryHintDiffersFromVisualLabel':bool(hint and r['label'] and hint!=r['label']),'label':r['label'],'visualLabel':r['label'],'legibility':('notApplicable' if r['stratum']=='nonCpu' else r['legibility']),'sourceRelation':'newSourcePageWithinDocumentedIndex','sourceKey':c.key(r['sourceUrl']),'sourceOriginalPhotographerVerified':False,'fpo':reading.get('fpo'),'sSpec':reading.get('sSpec'),'opn':reading.get('opn'),'serial':reading.get('serial'),'independentUnitVerified':False,'sourceIndependenceStatus':'pending-claude-review','claudeReviewStatus':'pending','frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'recognitionExecuted':False,'reencoded':False,'note':note,'dedup':{'referencePathsCompared':2599,'referenceMatches':[],'candidatePhotoGroup':r['photoGroup'],'unitGroup':r['unitGroup'],'auditPath':str(c.RUN/'preselection-v002-audit.json'),'visibleIdentityCheck':'Human transcribed FPO/serial checked against documentary index, formal plan and holdout4; unknown old identities remain a limitation'}})
 if r['stratum']!='main':x['expectedAction']='abstain'
 items.append(x)
c.save(c.RUN/'copy-ledger.json',ledger)

before=c.read(c.RUN/'protected-before.json')
def check(k):
 path=Path(k)
 return k,c.sha(path) if path.is_file() else None
with ThreadPoolExecutor(max_workers=4) as ex:after=dict(ex.map(check,before))
diff=[{'path':k,'beforeSha256':v,'afterSha256':after[k]} for k,v in before.items() if v!=after[k]]
c.save(c.RUN/'protected-after.json',after)
c.save(c.RUN/'protected-diff.json',{'checked':len(before),'changes':diff,'changedCount':len(diff),'notes':'Compared all preexisting protected files; no restoration or writes to these files performed.'})
assert c.sha(c.read(c.RUN/'baseline.json')['formalPlan'])==c.read(c.RUN/'baseline.json')['formalPlanSha']

perlabel=[]
for q in p['quotas']:
 raw=[r for r in rec.values() if r.get('label')==q['label']]
 retained=[r for r in p['selected'] if r['label']==q['label'] and r['stratum']=='main']
 perlabel.append({**q,'publicOriginalsDownloadedUnderHint':len(raw),'retained':len(retained),'shortfallReason':None if q['散片']['missing']+q['盒裝']['missing']==0 else 'This searched public sample did not provide enough eligible independent readable photos in this exact label/category after quality, identity, fingerprint and fixed-quota checks. Other suffixes, unreadable views, renders/overlays and reused sources were not substituted.'})
stats={**p['stats'],'legibleMain':sum(x['stratum']=='main' and x['legibility']=='legible' for x in items),'notLegibleChallenge':sum(x['stratum']=='notLegibleSupportedCpu' for x in items),'allUnitGroups':len({x['unitGroup'] for x in items}),'mainUnitGroups':len({x['unitGroup'] for x in items if x['stratum']=='main'}),'mainSourceDomains':dict(Counter(x['sourceDomain'] for x in items if x['stratum']=='main')),'challengeSourceDomains':dict(Counter(x['sourceDomain'] for x in items if x['stratum']!='main')),'protectedFilesChecked':len(before),'protectedChanged':len(diff)}
sources={}
for stratum in ['main','challenge']:
 rs=[x for x in items if (x['stratum']=='main')==(stratum=='main')];ct=Counter(x['sourceGroup'] for x in rs)
 assert all(v/len(rs)<=.1 for v in ct.values())
 sources[stratum]={'actualCount':len(rs),'sourceGroups':[{'sourceGroup':k,'count':v,'fraction':v/len(rs),'environmentNotes':list(dict.fromkeys(x['environmentNote'] for x in rs if x['sourceGroup']==k))} for k,v in ct.most_common()],'domainCounts':dict(Counter(x['sourceDomain'] for x in rs))}
shortfalls=[q for q in perlabel if q['散片']['missing']+q['盒裝']['missing']]
c.save(c.RUN/'quota-report.json',{'target':{'main':300,'散片':150,'盒裝':150,'challenge':100},'actual':stats,'byLabel':perlabel,'challenge':{'target':{'notLegibleSupportedCpu':40,'unsupportedCpu':30,'nonCpu':30},'actual':stats['challengeByStratum']},'unfilledQuotasNotRedistributed':True})
c.save(c.RUN/'missing-by-label.json',shortfalls)
c.save(c.RUN/'source-report.json',sources)
c.save(c.RUN/'rejected.json',p['rejected'])
c.save(c.RUN/'selection.json',{'version':1,'status':'partial-quota-collection-pending-independent-review','protocolPath':str(c.RUN/'protocol.json'),'seed':2026112805,'stats':stats,'items':items,'quotas':perlabel,'missingByLabelPath':str(c.RUN/'missing-by-label.json'),'rejectedPath':str(c.RUN/'rejected.json'),'dedupAuditPath':str(c.RUN/'preselection-v002-audit.json'),'sourceReportPath':str(c.RUN/'source-report.json'),'protectedDiffPath':str(c.RUN/'protected-diff.json'),'frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'recognitionExecuted':False,'limitations':audit['limitations']+['Main target is short by124:62 bare and62 boxed. This is a review handoff of the best-effort collected sample, not a completed400-photo set.','Marketplace platform concentration remains high even with public-owner and human-background grouping. Claude must check original photography/source independence.','Photograph authenticity can be screened visually but cannot be proved from public compressed images.','No YouTube internal video frame passed selection; selected YouTube item is an original thumbnail photograph without overlays.']})
table=['| 型號 | 散片 目標/實際/缺 | 盒裝 目標/實際/缺 |','|---|---:|---:|']
for q in perlabel:table.append('| '+q['label']+' | '+' | '.join('/'.join(str(q[cat][k]) for k in ['target','actual','missing']) for cat in ['散片','盒裝'])+' |')
report='''# Holdout5 collection review handoff

Status: partial quota collection; pending Claude review; not frozen and not permitted for model evaluation.

Human review only. No OCR, classifier, Gemma, training or recognition execution. Original download bytes copied exclusively without reencoding. No old image/run/model/site file was edited.

Collected 176 clear main candidates (88 bare, 88 boxed), across94 supported labels;100 challenge photos (40 notLegible,30 unsupported,30 nonCPU). The main target remains short124 (62 per category); quotas were not reassigned to easier labels. Missing models/categories are in missing-by-label.json.

Downloaded1643 originals, reviewed contact sheets and retained original-size model readings;433 human-eligible pool entries,427 after extended audit,276 selected by fixed seeded priority and quotas. Recomputed SHA, EXIF RGB pixel hashes and64bit dHash; near duplicate requires distance<=8 AND RGB24x24 MAE<18. Compared2599 reference paths/2320 unique SHA plus all download pairs. Reference-linked pages and known same-FPO units were excluded. Raw fingerprints/pairs and merged unit groups are in preselection-v002-audit.json. None of the selected photos has a detected reference or selected-photo fingerprint match.

Source groups use public-owner hashes with physical background notes for Kleinanzeigen; marketplace pages alone are not independence evidence. PayMore is one group, FuturePublishing is one group and HDYY language sites one group. Largest main group9/176; largest challenge group3/100. Nevertheless the Kleinanzeigen platform is dominant; source-report.json reports domains separately. Independent unit/source identity remains unproven where old/new serials or original photography are unavailable.

Review priorities: exact suffixes and search/visual mismatches; h5b05-227-i01 (faint12900K); h5b05-120-i02 (small8400F box window); all notLegible truths; matching FPO across different pages; original photography of shop/editorial reposts; multiple-box lot images; source owner/environment grouping.

Known exclusions include Yahoo13700K L230E344 (formal box photo), Tek14600K X334P191, TechPowerUp13900K X233K604 plus alternate04-099 view, suspected edited9600/9600X identity, watermarked/redacted/render/screen photos. Documentary FPO/serial absence is not proof of a different CPU.

Protected comparison: '''+str(len(before))+' files; '+str(len(diff))+''' changed. See protected-diff.json. Base formal split-plan SHA remains efbc942985c64bd41f46f773350cfe3511cbe211257db594f08133919a7d3d5a.

Selection and original photos are ready for independent review. No freezing or evaluation is authorized by this collection handoff.

'''+ '\n'.join(table)+'\n'
with (c.RUN/'collection-report.md').open('x',encoding='utf-8') as f:f.write(report)
c.save(c.RUN/'delivery-verification.json',{'copied':len(ledger),'allCopyHashesVerified':True,'allDestinationsNew':True,'selectedPhotoGroupsUnique':len({x['photoGroup'] for x in items})==len(items),'maxPerUnit':max(Counter(x['unitGroup'] for x in items).values()),'maxPerLabel':max(Counter(x['label'] for x in items if x['label']).values()),'protectedChanged':len(diff),'formalPlanUnchanged':True,'selectionSha256':c.sha(c.RUN/'selection.json'),'recognitionExecuted':False,'trainingExecuted':False})
print(json.dumps({'stats':stats,'selectionSha256':c.sha(c.RUN/'selection.json'),'destination':str(c.DEST)},ensure_ascii=False),flush=True)
