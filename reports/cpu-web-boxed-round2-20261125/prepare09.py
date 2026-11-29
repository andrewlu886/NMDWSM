from collect import *
allrows=[]
for n in range(1,40):
    p=OUT/f'fetch{n:02d}.json'
    if p.exists():allrows+=read(p)
def find(prefix):return dict(next(r for r in allrows if r.get('sha256','').startswith(prefix)))
specs=[('5f49a2b41e',{'model':'R7-5700','serialCandidate':'9AMY963S50446'}),('5f600b06a5',{'model':'R7-8700F','opn':'100-000001590'}),('9a2a20f377',{'model':'i9-13900K','sSpec':'SRMBH','fpo':'X233K597','serial':'U2X581V800409'}),('688cb3a220',{'model':'Ultra 9 285K','sSpec':'SRQD5'})]
rows=[]
for prefix,reading in specs:
    r=find(prefix);r.update(reading=reading,entityGroup='codexr2:'+r['model']+':'+reading.get('fpo','source:'+prefix),codexVerdict='pass-pending-claude',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
        codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},
        identityLimitation='Source grouping when serial/FPO not uniquely readable; independent unit unverified.')
    rows.append(r)
save(OUT/'selection09-input.json',rows)
c=read(OUT/'claude-r2-batch02.json')['rows']
for r in c:r.update(codexVerdict='pass',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',sourcePageVerified=False,imageToPageMatchVerified=False,admissionExecuted=False,trainingExecuted=False,codexVisualReview={'viewedOriginalResolution':True,'cleanPhysicalPhoto':True,'modelVisibleOnBoxOrWindow':True})
save(OUT/'claude-batch02-independent-input.json',c)
models={r['model'] for r in rows+c}
legacy=[r for r in read(PLAN)['rows'] if r.get('model',r.get('label')) in models or Path(r['path']).parent.parent.name in models]
legacy += [r for r in read(OUT/'reference-fingerprints.json') if r['scope']=='pending' and Path(r['path']).parent.parent.name in models]
save(OUT/'legacy-b09-index.json',legacy);print(len(legacy))
