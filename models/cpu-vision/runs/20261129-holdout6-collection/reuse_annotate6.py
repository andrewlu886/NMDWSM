"""Record independent visual review; no recognition or modification of old sets."""
import collect6 as c
from collections import Counter

rows=c.read(c.RUN/'reuse-native-priority.json')
corrections={
 'h5b05-064-i01':('Ultra 5 225F',{'model':'Intel Core Ultra 5 225F','sspec':'SRQD2','fpo':'X447H020'},'Full 225F and SRQD2 can be read at original size; glare and small text make this borderline, never an unreadable negative.'),
 'h5b03-090-i02':('R5-8600G',{'model':'AMD Ryzen 5 8600G','opn':'100-000001237','batch':'EJ2405PGY','serial':'9ADD238W40361','serialCertain':False},'Full 8600G can be read through plastic at original size; warm glare makes this borderline, never an unreadable negative.'),
}
out=[]
for r in rows:
 q=dict(r);old=r['originalId'];s=r['stratum']
 q.update(humanReviewed=True,humanReviewRequiredAgain=False,status='eligible-pending-identity-and-caps',origin='holdout5-unselected-pool',reviewBorderline=False,reviewBorderlineReason=None)
 q['visualLabel']=r.get('label') if s=='main' else None
 q['nativeInspected']=s!='nonCpu' or old=='h5b03-150-i02'
 q['humanReviewMethod']='original-size plus contact sheet' if q['nativeInspected'] else 'contact sheet: physical non-CPU object'
 q['readingScope']='Full model independently read; old identity text retained for conservative grouping; not every serial is certified' if s=='main' else 'No complete supported SKU visible in this view; identity comes only from same public listing'
 if s=='nonCpu':q['readingScope']='Physical non-CPU object visually confirmed; no CPU label assertion'
 if old in corrections:
  label,reading,note=corrections[old];q.update(label=label,visualLabel=label,stratum='main',legibility='legible',category='散片',reading=reading,note=note,reviewBorderline=True,reviewBorderlineReason=note)
  q['unitGroup']='identity:'+label+(':'+reading['fpo'] if reading.get('fpo') else ':serial:'+reading['serial'])
 elif old=='h5b04-035-i01':
  q['readingScope']='Full Ryzen 9 9950X3D model independently legible; unverified small serial is not asserted as certain'
 elif old=='h5b03-040-i01':q['reading']={'model':'Intel Core i7-12700K','sspec':'SRL4N','fpo':'V135I804'}
 elif old=='h5b03-131-i04':q['reading']={'model':'Intel Core i5-13600KF','sspec':'SRMBE','fpo':'X248L034','serial':'U27L04201481','productCode':'BX8071513600KF'}
 elif old=='h5b04-016-i01':q['reading']={'model':'Intel Core i5-13500','sspec':'SRMBM','fpo':'X349L269'}
 if old=='h5b04-035-i01':q['reviewBorderline']=False
 if r.get('label')=='i5-14600K':q.update(reviewBorderline=True,reviewBorderlineReason='Original size complete model remains readable, but dim/reflective printing merits independent review')
 q['evaluationBucket']=('main-' if q['stratum']=='main' else 'challenge-')+('borderline' if q['reviewBorderline'] else ('core' if q['stratum']=='main' else q['stratum']))
 if q['stratum']=='notLegibleSupportedCpu':
  q['visualLabel']=None;q['groundTruthEvidence']='Supported model context only from the same listing/gallery; this backside or hidden-label view cannot assert a full SKU'
 q['note']=q.get('note') or q.get('environmentNote')
 out.append(q)
c.save(c.RUN/'human-review-reuse-v1.json',out)
print(dict(Counter((r['stratum'],r['evaluationBucket']) for r in out)))
