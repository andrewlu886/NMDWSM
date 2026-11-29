from collect import *
b=read(OUT/'batch08-audit.json');selected=[];excluded=[]
for r in b['rows']:
    h=r['sha256'][:10]
    if h in ['0f8480db77','e9fec94629']:
        r.update(codexVerdict='reject-formal-duplicate',countsAsNewGroup=False,countsTowardQuota=False)
        excluded.append(r);continue
    if h=='1f3422dd58':
        r.update(codexVerdict='hold-existing-pending-reevaluation',countsAsNewGroup=False,countsTowardQuota=False,
                 reading={'model':'i9-13900KS','sSpec':'SRMBX','fpo':'X322M165'},
                 existingPendingPath=r['codexDedup']['matches'][0]['path'],
                 reason='Same original already pending in first round as alternative-not-counted because model only in window. No formal fingerprint match. Request reviewer to decide eligibility under main188 window rule; do not count or treat duplicate file as a new group until reconciled.')
    if h=='1fd5b1a6ca':
        r.update(codexVerdict='uncertain-physical-cutout',countsAsNewGroup=False,countsTowardQuota=False,
                 reason='Image looks like physical retail-box photograph with a cutout white background and complete 285 in window. Need reviewer to assess physical/cutout quality; no serial read. Source page HTML has no matching image, preserve false.')
    selected.append(r)
b.update(rows=selected,excluded=excluded,sameModelIdentityReview={'legacyIndex':'legacy-b08-index.json','rowsViewed':86,'physicalIndependenceVerified':False},
         note='3 clean new box candidates plus 2 explicit non-counted questions. Two formal duplicates excluded, including exact formal 265F and recompressed 285K.')
save(OUT/'batch08.json',b)
