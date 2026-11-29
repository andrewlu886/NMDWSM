from collect import *

def find(prefix):
    for n in range(1,25):
        p=OUT/f'fetch{n:02d}.json'
        if p.exists():
            for r in read(p):
                if r.get('sha256','').startswith(prefix):return dict(r)
    raise ValueError(prefix)

specs=[('27ca46f358',{'model':'Ultra 5 250K Plus','sSpecCandidate':'SA4UZ','fpoCandidate':'V614G836'},['560cb70b59']),
       ('e28c3f63cb',{'model':'Ultra 5 250K Plus','sSpec':'SA4UZ','fpo':'V622E243','supportingBoxSerials':['86HF811300760','86QW627703156']},['32e08a309b','1f5f531618']),
       ('134ef34609',{'model':'Ultra 7 270K Plus'},[]),
       ('18a52838e5',{'model':'Ultra 5 225','sSpec':'SRQCZ','fpo':'L433G337'},['2959bf970e']),
       ('7f12fbc76b',{'model':'i9-14900KS','sSpec':'SRN7R','fpo':'L417F285'},['00252eb951'])]
rows=[]
for prefix,reading,support in specs:
    r=find(prefix);r.update(reading=reading,entityGroup='codexr2:'+r['model']+':'+reading.get('fpo','source:'+prefix),
        codexVerdict='pass',countsAsNewGroup=True,countsTowardQuota=True,quotaRole='round2-boxed',
        admissionExecuted=False,trainingExecuted=False,
        codexVisualReview={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True,
            'watermarkDetected':False,'mosaicOrDigitalRedactionDetected':False,'retouchedByCodex':False},
        identityLimitation='Source-photo grouping when serial/FPO not uniquely readable; physical independence unverified. A photo with multiple boxes counts as one source group only.')
    r['sameSourceSupportingViews']=[{**find(x),'countsAdditionalGroup':False} for x in support]
    rows.append(r)
save(OUT/'selection06-input.json',rows)
models={r['model'] for r in rows}|{'R5-9600','Ultra 5 250KF Plus'}
legacy=[r for r in read(PLAN)['rows'] if r.get('model') in models]
print('plan sample keys',list(read(PLAN)['rows'][0]))
if not legacy:
    legacy=[r for r in read(PLAN)['rows'] if any(m in r['path'].split('cpu訓練')[-1].split('\\')[:2] for m in models)]
legacy += [r for r in read(OUT/'reference-fingerprints.json') if r['scope']=='pending' and any(m==Path(r['path']).parent.parent.name for m in models)]
save(OUT/'legacy-b06-index.json',legacy)
print('legacy',len(legacy))
c=read(OUT/'claude-r2-batch01.json')['rows'];verified=[];crop_checks=[]
for r in c:
    if r['claudeVerdict']!='pass-pending-codex':continue
    r=dict(r);r['codexVisualReview']={'viewedOriginalResolution':True,'modelVisibleOnBoxOrWindow':True,'cleanPhysicalPhoto':True}
    if 'crop' in r:
        parent=r['path'];crop=r['crop'];h,_=fp(crop['path']);assert h['sha256']==crop['sha256']
        with Image.open(parent) as a,Image.open(crop['path']) as b:
            expected=ImageOps.exif_transpose(a).convert('RGB').crop(crop['cropBoxXYXY'])
            assert np.array_equal(np.asarray(expected),np.asarray(b.convert('RGB')))
        crop_checks.append({'parentPath':parent,'parentSha256':sha(parent),'cropPath':crop['path'],'cropSha256':h['sha256'],'cropBoxXYXY':crop['cropBoxXYXY'],'exactPixelEquality':True})
        r.update(path=crop['path'],sha256=crop['sha256'],derivedFrom=r['id'],mustShareSplitWith=r['id'],countsAsIndependentCpu=False,isDerived=True)
        r['id']+=':crop'
    r.update(codexVerdict='pass',countsAsNewGroup=True,countsTowardQuota=not r['sha256'].startswith('e1d89bc3c6'),quotaRole='round2-boxed',admissionExecuted=False,trainingExecuted=False,
        sourcePageVerified=False,imageToPageMatchVerified=False)
    if r['sha256'].startswith('e1d89bc3c6'):
        r.update(codexVerdict='reserve-not-counted',countsAsNewGroup=False,reason='Two other clean 9600 sources fill quota; this image includes a shipping address label and is not selected.')
    verified.append(r)
save(OUT/'claude-batch01-independent-input.json',verified)
save(OUT/'claude-batch01-crop-independent.json',crop_checks)
