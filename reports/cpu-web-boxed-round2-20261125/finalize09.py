from collect import *
b=read(OUT/'batch09b-audit.json');assert not any(r['codexDedup']['matches'] for r in b['rows'])
for r in b['rows']:
    if r['sha256'].startswith('9c6b3aecc5'):
        r['reading']['fpo']='X243K492';r['entityGroup']='codexr2:i9-13900K:X243K492'
b['sameModelIdentityReview']={'legacyIndex':'legacy-b09-index.json','rowsViewed':70,'physicalIndependenceVerified':False,'knownRejectedIdentity':'13900K 9a2a20f377 / X233K597 is already admitted as cropped derivative 973cad5fa4; original staged copy excluded despite no direct formal fingerprint hit.'}
b['claudeFoundIndependentlyVerified']=read(OUT/'claude-batch02-independent-audit.json')['rows']
assert not any(r['codexDedup']['matches'] for r in b['claudeFoundIndependentlyVerified'])
b['reviewItems']=7;b['newCodexCandidates']=4;b['claudeCandidatesIndependentlyPassed']=3
save(OUT/'batch09.json',b)
