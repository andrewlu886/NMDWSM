import sys
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,read,save_new

data=read(OUT/'batch05-fetch-results-audited.json')
notes={
'fb846261ea':({'model':'Ultra 5 225','sSpec':'SRQCG','fpo':'V434H707'},'candidate; two CPUs with same FPO, count one group; verify S-spec variant', [980,60,1795,1035]),
'692565a5b5':({'model':'Ultra 5 245'},'reject-by-codex: template/render lacks S-spec and FPO',None),
'dd2d84636e':({'model':'i3-14100F','sSpec':'SRMX2','fpo':'X345Q271'},'candidate; readable installed CPU, please compare same-model legacy FPO',None),
'd71fac425c':({'model':'i7-14700F','sSpec':'SRN3Y','fpo':'X338Q965'},'reject-by-codex: formal fingerprint duplicate and F suffix inconsistent with SRN3Y',None),
'408bbb8b66':({'model':'Ultra 5 250K Plus','sSpec':'SA4UZ','fpo':'V552G556'},'same FPO as formal Ultra 5 250K Plus bare 002; media review window box, not retail box; cannot count as a new CPU group',None),
'55a1b28305':({'model':'i5-14500'},'reject-by-codex: underside only, no identifying top text',None),
'7a3bd6313b':({'model':'i5-13600KF'},'reject-by-codex: CPU too small to read model/S-spec/FPO',None),
}
for r in data:
    reading,note,crop=notes[r['sha256'][:10]]
    r.update(reading=reading,codexAssessment=note,cropNeeded=bool(crop),suggestedCropBoxXYXY=crop)
    ident=reading.get('fpo')
    if ident:r['suggestedEntityGroup']='web20261124:'+r['model']+':'+ident
    save_new(Path(r['path']).parent.parent/('pending_'+r['sha256'][:10]+'_visual-v1.json'),r)
save_new(OUT/'batch05-visual-request.json',data)
