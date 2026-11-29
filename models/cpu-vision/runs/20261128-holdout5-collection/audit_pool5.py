import collect5 as c
import sys,re,json
from collections import Counter
eligible=[];reject=[]
for p in sorted(c.RUN.glob('human-review-*.json')):
 d=c.read(p);eligible.extend(d.get('eligible',[]));reject.extend(d.get('rejectedGroups',[]))
for p in sorted(c.RUN.glob('human-review-amendments-*.json')):
 d=c.read(p)
 for fix in d.get('corrections',[]):
  for r in eligible:
   if r['id']==fix['id']:r.update({k:v for k,v in fix.items() if k!='reason'});r['amendmentReason']=fix['reason']
 reject.extend(d.get('rejectedGroups',[]))
records={}
for p in c.RUN.glob('fetched-*.json'):
 for r in c.read(p):records[r['id']]=r
for p in (c.RUN/'download-records').glob('*.json'):
 r=c.read(p);records[r['id']]=r
docs=[]
for s,v in c.read(c.RUN/'documentary-identities.json').items():docs.append({'scope':'pre-holdout4-documentary-index','sha256':s,'text':json.dumps(v).upper()})
for p in [c.H4/'selection.json',c.H4/'claude-review.json',c.H4/'review-notes.json',c.RUN.parent/'20261126-12100-fix/split-plan.json']:
 if p.exists():
  d=c.read(p);data=d.get('items',d.get('rows',d)) if isinstance(d,dict) else d
  if isinstance(data,list):
   for r in data:docs.append({'scope':str(p),'id':r.get('id'),'text':json.dumps(r).upper()})
  else:docs.append({'scope':str(p),'text':json.dumps(data).upper()})
out=[]
for r in eligible:
 if r['id'] not in records:continue
 q=records[r['id']];reasons=[]
 for g in reject:
  if r['id'].startswith(g['idPrefix']):reasons.append({'reason':g['reason'],'type':'human-rejected-group'})
 if q.get('dedup',{}).get('matches'):reasons.append({'type':'reference-fingerprint','matches':q['dedup']['matches']})
 readings=r.get('reading',{})
 ids={k:v for k,v in readings.items() if k.lower() in {'fpo','serial'} and isinstance(v,str) and len(v)>=8}
 hits=[]
 for k,v in ids.items():
  for d in docs:
   if v.upper() in d['text']:hits.append({'field':k,'identity':v,**{kk:vv for kk,vv in d.items() if kk!='text'}})
 if hits:reasons.append({'type':'documentary-identity','matches':hits})
 out.append({**q,**r,'reviewAudit':{'eligibleAfterCurrentAudit':not reasons,'exclusions':reasons,'identityLimit':'Visible recorded identities checked; unrecorded old serials and unreadable new serials require independent visual review, not proven independent.'}})
c.save(c.RUN/sys.argv[1],out)
print(json.dumps({'reviewedEligible':len(out),'remaining':sum(r['reviewAudit']['eligibleAfterCurrentAudit'] for r in out),'excluded':[{ 'id':r['id'],'types':[x['type'] for x in r['reviewAudit']['exclusions']]} for r in out if not r['reviewAudit']['eligibleAfterCurrentAudit']]},ensure_ascii=False),flush=True)
