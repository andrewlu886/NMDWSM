from collect import *
allrows=[]
for n in range(1,31):
    p=OUT/f'fetch{n:02d}.json'
    if p.exists():allrows+=read(p)
def find(prefix):return dict(next(r for r in allrows if r.get('sha256','').startswith(prefix)))
specs=[('40e4ef6da4',{'model':'i9-12900K','sSpec':'SRL4H','fpo':'V216E100','serial':'828H31P201889'},['76e951e33d']),
       ('f93a83bcd4',{'model':'i5-14400','sSpec':'SRN3Q','fpo':'V436I386'},['f550921bc5']),
       ('6ce90ff3fd',{'model':'i5-12600'},[]),
       ('c24c455eaf',{'model':'R5-5600GT','serialCandidate':'9MT6848V50073'},['b7a9b7c859']),
       ('1bc6131fe2',{'model':'R7-5800XT','serialCandidate':'9LQ7782Q40269'},[])]
rows=[]
for prefix,reading,support in specs:
    r=find(prefix);r.update(reading=reading,entityGroup='codexr2:'+r['model']+':'+reading.get('fpo',reading.get('serial','source:'+prefix)),codexVerdict='pass',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
        codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},
        identityLimitation='Source grouping if serial uncertain. Some legacy markings unreadable; independent unit remains unverified.')
    r['sameSourceSupportingViews']=[{**find(x),'countsAdditionalGroup':False} for x in support]
    rows.append(r)
save(OUT/'selection07-input.json',rows)
models={r['model'] for r in rows}
legacy=[r for r in read(PLAN)['rows'] if r.get('model',r.get('label')) in models or Path(r['path']).parent.parent.name in models]
legacy += [r for r in read(OUT/'reference-fingerprints.json') if r['scope']=='pending' and Path(r['path']).parent.parent.name in models]
save(OUT/'legacy-b07-index.json',legacy)
print(len(legacy))
