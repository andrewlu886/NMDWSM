import collect6 as c
rows=c.read(c.RUN/'reuse-native-priority-v2.json');out=[]
for r in rows:
 q=dict(r);q.update(visualLabel=r['label'],humanReviewed=True,nativeInspected=True,humanReviewRequiredAgain=False,status='eligible-pending-identity-and-caps',reviewBorderline=False,reviewBorderlineReason=None,evaluationBucket='main-core',origin='holdout5-unselected-pool')
 q['humanReviewMethod']='Contact sheet and independent original-size visual reread'
 q['readingScope']='Complete model reread independently. Tiny identity text is retained conservatively from prior pool transcription unless explicitly corrected; independence is not certified.'
 if r['originalId']=='h5b04-104-i01':q['reading']={**r['reading'],'serialCertain':False};q['note']='CPU and retail box composition; full 9900X legible; small serial not certified'
 if r['originalId']=='h5b03-184-i01':q['note']='Physical retail package/visible CPU composition, full 9850X3D readable; natural oblique angle'
 if r['originalId']=='h5b05-043-i02':q['reading']={'model':'AMD Ryzen 7 8700F','opn':'100-000001590','batch':'EJ2410SUY','serial':'9MC0989040027'}
 out.append(q)
c.save(c.RUN/'human-review-reuse-v2.json',out);print('Reviewed additional main',len(out))
