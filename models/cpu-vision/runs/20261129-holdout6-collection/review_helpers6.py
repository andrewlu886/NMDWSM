"""Human annotation helpers only; never infer labels from filenames/search hints."""
import collect6 as c
from pathlib import Path
import sys

def annotate(batch, choices, rejects):
 inp=c.RUN/f'fetched-{batch}.json'
 if not inp.exists():inp=c.RUN/f'review-snapshot{batch}.json'
 rows=c.read(inp);out=[]
 for r in rows:
  k=r['id']
  if k in choices:
   label,category,stratum,reading,note,*extra=choices[k]
   q={**r,'visualLabel':label,'label':label,'category':category,'stratum':stratum,'legibility':'notLegible' if stratum=='notLegibleSupportedCpu' else 'legible','reading':reading,'environmentNote':note,'note':note,'humanReviewed':True,'nativeInspected':True,'status':'eligible-pending-identity-and-caps','reviewBorderline':bool(extra and extra[0]),'reviewBorderlineReason':extra[1] if len(extra)>1 else None}
   q['evaluationBucket']=('main-' if stratum=='main' else 'challenge-')+('borderline' if q['reviewBorderline'] else ('core' if stratum=='main' else stratum))
   if stratum=='notLegibleSupportedCpu':q['visualLabel']=None;q['groundTruthEvidence']='Same public listing/gallery; full model is not legible in this photo, so no photo-level SKU assertion'
   q['unitGroup']='h6:listing:'+c.hashlib.sha256(c.key(r['sourceUrl']).encode()).hexdigest()[:16]
   if reading.get('serial'):q['unitGroup']='identity:'+label+':serial:'+reading['serial']
   elif reading.get('fpo'):q['unitGroup']='identity:'+label+':fpo:'+reading['fpo']
   out.append(q)
  else:out.append({**r,'status':'rejected','reason':rejects.get(k,'Not selected: public-original acquisition failure or duplicate/reference match'),'humanReviewed':k in rejects})
 c.save(c.RUN/f'human-review-{batch}.json',out)
 print('review',batch,'eligible',sum(r['status'].startswith('eligible') for r in out),'rejected',sum(r['status']=='rejected' for r in out))

if __name__=='__main__':
 batch=sys.argv[1];name=sys.argv[2]
 rows=[c.read(p) for p in sorted((c.RUN/'download-records').glob('*.json')) if p.name.startswith('h6b'+batch+'-')]
 rows=[r for r in rows if r.get('fetchStatus')=='downloaded-original' and not r.get('dedup',{}).get('matches')]
 c.save(c.RUN/(name+'.json'),rows);c.sheets(c.RUN/(name+'.json'),c.RUN/name)
