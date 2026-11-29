"""Append-only human-review correction; preserve all existing images and reports."""
import collect6 as c
from pathlib import Path

old=c.read(c.RUN/'selection.json');new=c.read(c.RUN/'selection-proposed-v5.json')
before={x['id']:x for x in old['items']};after={x['id']:x for x in new['items']}
assert {x['id'] for x in old['items'] if x['evaluationBucket']=='main-core'}=={x['id'] for x in new['items'] if x['evaluationBucket']=='main-core'}
assert new['stats']['remainingMainCore']==0 and not any(new['stats']['remainingChallengeCore'].values())
ledger=c.read(c.RUN/'copy-ledger.json');known={x['destination']:x for x in ledger};plan=[]
for x in new['items']:
 label=x.get('contextLabel') or x.get('label')
 parent=c.DEST/'_challenge'/'nonCpu' if x['stratum']=='nonCpu' else c.DEST/label/x['category']
 p=parent/(x['id']+'_'+x['sha256'][:10]+Path(x['cachePath']).suffix)
 assert c.sha(x['cachePath'])==x['sha256']
 if p.exists():assert str(p) in known and c.sha(p)==x['sha256'],str(p)
 plan.append((x,p))
c.save(c.RUN/'copy-plan-v2.json',{'proposal':str(c.RUN/'selection-proposed-v5.json'),'proposalSha256':c.sha(c.RUN/'selection-proposed-v5.json'),'rows':[{'id':x['id'],'source':x['cachePath'],'destination':str(p),'sha256':x['sha256'],'alreadyExists':p.exists()} for x,p in plan]})
receipts=c.RUN/'copy-receipts-v2';receipts.mkdir(exist_ok=False);rows=[]
for x,p in plan:
 exists=p.exists()
 if not exists:
  p.parent.mkdir(parents=True,exist_ok=True)
  with Path(x['cachePath']).open('rb') as src,p.open('xb') as dst:
   while b:=src.read(1048576):dst.write(b)
 assert c.sha(p)==x['sha256']
 x['path']=str(p);x['reencoded']=False
 row={'id':x['id'],'source':x['cachePath'],'destination':str(p),'sha256':x['sha256'],'action':'verified-existing-original-copy' if exists else 'exclusive-original-byte-copy','overwritten':False}
 rows.append(row);c.save(receipts/(x['id']+'.json'),row)
removed=[{'id':i,'reason':c.read(c.RUN/'candidate-audit-final-v5.json')['excludedOrReserve'].get(i),'oldPath':before[i]['path'],'imageFilePreserved':True} for i in before if i not in after]
changes=[]
for i in before.keys()&after.keys():
 changed={k:{'before':before[i].get(k),'after':after[i].get(k)} for k in ['label','visualLabel','stratum','legibility','evaluationBucket','reviewBorderline','reviewBorderlineReason','reading','unitGroup','sourceGroup'] if before[i].get(k)!=after[i].get(k)}
 if changed:changes.append({'id':i,'changes':changed})
diff={'supersedes':str(c.RUN/'selection.json'),'oldSha256':c.sha(c.RUN/'selection.json'),'removed':removed,'added':[i for i in after if i not in before],'changedReviewFields':changes,'mainCoreIdsUnchanged':True,'reason':'Human unreadable-negative guard and conservative same-listing reference protection; no model outcomes used','oldFilesPreserved':True}
c.save(c.RUN/'selection-diff-v1-v2.json',diff)
new.update(version=2,supersedes=str(c.RUN/'selection.json'),supersedesSha256=c.sha(c.RUN/'selection.json'),selectionDiffRecord=str(c.RUN/'selection-diff-v1-v2.json'))
new['limitations']=[x for x in new['limitations'] if '54/46' not in x]+['Main-core category mix51 bare/49 boxed; platform mix86 Kleinanzeigen/14 other. Descriptive sample, not a claim of deployment representativeness.']
c.save(c.RUN/'copy-ledger-v2.json',rows);c.save(c.RUN/'selection-v2.json',new)
print(c.json.dumps({'selection':str(c.RUN/'selection-v2.json'),'sha256':c.sha(c.RUN/'selection-v2.json'),'selected':len(rows),'newCopies':sum(x['action']=='exclusive-original-byte-copy' for x in rows),'diff':diff},ensure_ascii=False),flush=True)
