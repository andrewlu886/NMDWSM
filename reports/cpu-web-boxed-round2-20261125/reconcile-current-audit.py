from collect import *
a=read(OUT/'approved-current-fingerprints-v001.json');expected=[];unexpected=[]
for r in a['rows']:
    for m in r['codexDedup']['matches']:
        if r.get('sameShaNewCopyNotCounted')==m['path'] and r['sha256']==m['sha256'] and m['scope']=='pending':expected.append({'candidate':r['id'],'duplicate':m,'countsAsAdditionalGroup':False})
        else:unexpected.append({'candidate':r['id'],'match':m})
assert not unexpected
result={'approvedSourceGroups':len(a['rows']),'formalComparisonsPerCandidate':1573,'formalMatches':0,'unexpectedMatches':unexpected,'expectedDuplicateCopies':expected,
        'fingerprintMethod':{'sha256':True,'pixelHash':'EXIF transpose RGB bytes plus str(size), SHA256','nearDuplicate':'64-bit dHash Hamming <=8 AND 24x24 RGB BICUBIC MAE <18'},
        'sourceFileShaRecomputed':True,'allIndependentUnitVerified':False,'protectedRecord':str(OUT/'protected-after-v001.json'),'admissionExecuted':False,'trainingExecuted':False}
save(OUT/'dedup-reconciliation-v001.json',result)
report=read(OUT/'approved-pending-v001.json');report['rows']=a['rows'];report['latestFingerprintAudit']=str(OUT/'approved-current-fingerprints-v001.json');report['dedupReconciliation']=str(OUT/'dedup-reconciliation-v001.json');report['protectedCheck']=str(OUT/'protected-after-v001.json')
save(OUT/'approved-pending-v002.json',report)
print('unexpected',len(unexpected),'expected copies',len(expected))
