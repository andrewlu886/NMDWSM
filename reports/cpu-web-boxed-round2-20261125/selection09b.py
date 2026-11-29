from collect import *
b=read(OUT/'selection09-input.json');b=[r for r in b if not r['sha256'].startswith('9a2a20f377')]
r=dict(next(r for r in read(OUT/'fetch40.json') if r.get('sha256','').startswith('9c6b3aecc5')))
r.update(reading={'model':'i9-13900K','sSpec':'SRMBH','fpo':'X243K482'},entityGroup='codexr2:i9-13900K:X243K482',codexVerdict='pass-pending-claude',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
        codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},identityLimitation='Model visible on outer-box bottom label; same-source bare CPU supports FPO. Physical independence remains unverified.')
b.append(r)
save(OUT/'selection09b-input.json',b)
