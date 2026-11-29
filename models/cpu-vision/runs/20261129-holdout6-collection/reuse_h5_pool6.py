"""User-authorized never-evaluated H5 unselected pool; no recognition."""
import collect6 as c
from pathlib import Path
from collections import Counter
H5=c.RUN.parent/'20261128-holdout5-collection'
rejected=c.read(H5/'rejected-v2.json');pool={r['id']:r for r in c.read(H5/'pool-audit-05.json')}
allowed=[r for r in rejected if any(z.get('type')=='eligible-pool-not-selected' for z in r.get('reasons',[])) and not any(z.get('type') in {'reviewed-not-retained','human-group-exclusion'} for z in r.get('reasons',[]))]
assert len(allowed)==151
selected=c.read(H5/'selection-v2.json')['items'];units=set();groups=set();listing=set();identities=set()
def ident(r):
 d=r.get('reading') or {};return {(r.get('label') or r.get('visualLabel'),k,str(d[k]).upper()) for k in ['fpo','serial'] if d.get(k)}
for r in selected:
 units.update(r.get(k) for k in ['unitGroup','unitOriginal'] if r.get(k));groups.update(r.get(k) for k in ['sourceGroup','sourceGroupOriginal'] if r.get(k));listing.add(c.key(r['sourceUrl']));identities.update(ident(r))
groups.update({'kleinanzeigen.de:public-owner:39735328b3d8cf42','kleinanzeigen.de:public-owner:dc3333481ad37b29'})
canon={i:g for g,ids in c.read(H5/'preselection-v002-audit.json')['sameUnitMergedGroups'].items() for i in ids}
out=[];excluded=[]
for a in allowed:
 r=pool[a['id']];why=[]
 if r.get('unitGroup') in units or canon.get(r['id']) in units or ident(r)&identities:why.append('same unitGroup / visible identity as H5 selection-v2')
 if r.get('sourceGroup') in groups:why.append('same sourceGroup as H5 selection-v2')
 if c.key(r['sourceUrl']) in listing:why.append('same listing as H5 selection-v2')
 if why:excluded.append({**a,'reasonsH6':why});continue
 out.append({**r,'originalId':r['id'],'id':'h6reuse-'+r['id'],'cachePath':a['path'],'origin':'holdout5-unselected-pool','originRecord':str(H5/'rejected-v2.json'),'originRecordSha256':c.hashlib.sha256((H5/'rejected-v2.json').read_bytes()).hexdigest(),'originalExpectedSha256':a['sha256'],'unitGroup':canon.get(r['id'],r.get('unitGroup')),'oldPoolReadingForCrosscheck':r.get('reading'),'humanReviewRequiredAgain':True})
c.save(c.RUN/'reuse-h5-eligibility-prefilter.json',{'authorizedRows':151,'excluded':excluded,'remaining':len(out),'h5SelectedRows':len(selected),'h5SelectionSha256':c.hashlib.sha256((H5/'selection-v2.json').read_bytes()).hexdigest()})
c.save(c.RUN/'reuse-h5-input.json',out)
c.save(c.RUN/'protocol-addendum-01.json',{'authority':'Direct user authorization in current conversation','origin':'holdout5-unselected-pool','authorizedType':'eligible-pool-not-selected','authorizedRows':151,'neverExecutedRecognitionOrUsedForRuleTuning':'User-confirmed','excludedTypes':['reviewed-not-retained','human-group-exclusion'],'mustExclude':'Same H5 selection-v2 main/challenge unitGroup, sourceGroup or listing; other prior-set duplicates remain excluded','referencePolicy':'Keep all 22013 reference rows. Report known H5 unselected self/copy matches explicitly as provenance, never mistake those for unseen sources. No exemption for formal, H5 selection, or any other prior set. Recompute fingerprints and human readings before selection.','seed':2026112906,'sourceGroupMaximum':2,'frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False})
print('authorized',len(allowed),'excluded selected-group',len(excluded),'remaining',len(out),dict(Counter(r.get('stratum') for r in out)),flush=True)
refs=c.read(c.RUN/'reference-fingerprints-v2.json');rt=c.np.load(c.RUN/'reference-thumbs-v2.npz')['thumbs'];authorizedSha={r['sha256'] for r in allowed};result=[]
for n,r in enumerate(out,1):
 h,t=c.fp(r['cachePath']);assert h['sha256']==r['originalExpectedSha256'];hits=[];selfhits=[]
 for j,o in enumerate(refs):
  d=(int(h['dHash'],16)^int(o['dHash'],16)).bit_count();mae=float(c.np.abs(t-rt[j]).mean()) if d<=8 else None
  if h['sha256']==o['sha256'] or h['pixelHash']==o['pixelHash'] or (d<=8 and mae<18):
   z={'path':o['path'],'sha256':o['sha256'],'dHashDistance':d,'rgb24Mae':mae,'scopes':o.get('scopes')}
   if o['sha256'] in authorizedSha and Path(o['path']).is_relative_to(H5):selfhits.append(z)
   else:hits.append(z)
 result.append({**r,**h,'dedup':{'referencesCompared':len(refs),'matches':hits,'authorizedNeverEvaluatedH5SelfMatches':selfhits},'fetchStatus':'downloaded-original','reencoded':False})
c.save(c.RUN/'reuse-h5-fingerprinted.json',result)
clean=[r for r in result if not r['dedup']['matches']]
c.save(c.RUN/'reuse-h5-review.json',clean);c.sheets(c.RUN/'reuse-h5-review.json',c.RUN/'reuse-h5-review')
print('full-dedup passed',len(clean),'blocked',len(result)-len(clean),flush=True)
