from collect import *
rows=[]
for h in ['de0a856c77','0b4d77bc29']:
    r=dict(next(r for r in read(OUT/'fetch44.json') if r.get('sha256','').startswith(h)))
    r.update(reading={'model':'i9-12900K / LGA1700 on box front'},entityGroup='round2:i9-12900K:source:'+h,codexVerdict='pass-pending-claude',countsAsNewGroup=False,countsTowardQuota=False,quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
       codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},identityLimitation='Source-photo grouping, no serial. Only one of these two sources is needed for the one remaining 12900K group; reserve does not count twice.')
    rows.append(r)
save(OUT/'selection10-input.json',rows)
