from collect import *
models={'Ultra 5 250K Plus','Ultra 7 270K Plus','Ultra 5 225','i9-14900KS','R5-9600','Ultra 5 250KF Plus'}
legacy=[r for r in read(PLAN)['rows'] if r.get('model',r.get('label')) in models or Path(r['path']).parent.parent.name in models]
legacy += [r for r in read(OUT/'reference-fingerprints.json') if r['scope']=='pending' and Path(r['path']).parent.parent.name in models]
save(OUT/'legacy-b06-index-v002.json',legacy)
print('legacy',len(legacy))
b=read(OUT/'batch06-audit.json');assert not any(r['codexDedup']['matches'] for r in b['rows'])
b['sameModelIdentityReview']={'legacyIndex':'legacy-b06-index-v002.json','serialsNotAllReadable':True,'physicalIndependenceVerified':False,'newFpoComparisons':{'i9-14900KS':'L417F285 vs L335E982/L346F489/L350E654/X351P550/X352N876','Ultra 5 250K Plus':'V622E243 vs formal V621H877; first new source uncertain V614G836 grouped by source','Ultra 5 225':'L433G337 vs V434H707; no match'},'multiBoxPhotoPolicy':'m41259790823 is one source group; supporting two-box picture does not count as two groups'}
save(OUT/'batch06.json',b)
