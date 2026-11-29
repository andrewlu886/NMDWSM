from collect import *
allrows=[]
for n in range(1,33):
    p=OUT/f'fetch{n:02d}.json'
    if p.exists():allrows+=read(p)
def find(prefix):return dict(next(r for r in allrows if r.get('sha256','').startswith(prefix)))
specs=[('7bf11c8679',{'model':'Ultra 5 245K'},[]),('3c681939f0',{'model':'Ultra 5 235','sSpec':'SRQA5','fpo':'V448G866'},['1f48cdaa4b']),('1f3422dd58',{'model':'i9-13900KS','sSpec':'SRMBX','fpoCandidate':'X232M455'},[]),('0f8480db77',{'model':'Ultra 7 265F'},[]),('e9fec94629',{'model':'Ultra 9 285K'},[]),('1fd5b1a6ca',{'model':'Ultra 9 285'},[])]
rows=[]
for prefix,reading,support in specs:
    r=find(prefix);r.update(reading=reading,entityGroup='codexr2:'+r['model']+':'+reading.get('fpo','source:'+prefix),codexVerdict='pass-pending-claude',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
        codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},
        identityLimitation='Source grouping when serial/FPO not uniquely readable; independent unit unverified. Please scrutinize 285 image physical photo vs render/cutout and 285K angled small box label.')
    r['sameSourceSupportingViews']=[{**find(x),'countsAdditionalGroup':False} for x in support]
    rows.append(r)
save(OUT/'selection08-input.json',rows)
models={r['model'] for r in rows}
legacy=[r for r in read(PLAN)['rows'] if r.get('model',r.get('label')) in models or Path(r['path']).parent.parent.name in models]
legacy += [r for r in read(OUT/'reference-fingerprints.json') if r['scope']=='pending' and Path(r['path']).parent.parent.name in models]
save(OUT/'legacy-b08-index.json',legacy);print(len(legacy))
