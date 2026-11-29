"""Review-only replay using frozen feature/OCR/Gemma caches; no network, OCR, training or source edits.
Decision branches are extracted verbatim from Claude's source, not reimplemented.
Run with Python -B to avoid writes to reviewed source directories.
"""
import ast, collections, hashlib, json, pathlib, sys, textwrap
sys.dont_write_bytecode=True
ROOT=pathlib.Path(__file__).resolve().parents[2]
OUT=pathlib.Path(__file__).resolve().parent
RUN=ROOT/'models/cpu-vision/runs/20261122-train-v4'
sys.path.insert(0,str(ROOT/'scripts/cpu_vision'))
import numpy as np
import torch
import crossread_prototype as p
import text_v3 as v3
from evaluate_text_v3 import heads
def load(path):return json.loads(path.read_text(encoding='utf-8'))
def save(name,data):(OUT/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
source=(ROOT/'scripts/cpu_vision/crossread_prototype.py').read_text(encoding='utf-8')
lines=source.splitlines()
start=next(i for i,l in enumerate(lines) if 'base = decide_v3(' in l)
end=next(i for i,l in enumerate(lines) if "ok = label == r['label']" in l)
branch=textwrap.dedent('\n'.join(lines[start:end]))
body="labels=meta['labels']\nminimum=max(0.6,meta['policy']['ocrMinConfidence'])\nglines=gemma_lines(g)\nprobs={'head':[probs]}\ni=0\n"+branch+"\nreturn {'label':label,'reason':reason,'base':base,'gPrinted':sorted(g_printed),'gCoded':sorted(g_coded),'gAll':sorted(g_all),'ePrinted':sorted(e_printed),'eCoded':sorted(e_coded),'eRaw':e_raw,'eRawCodes':sorted(e_raw_codes)}"
env=dict(vars(p));exec('def reviewed_decision(easy,g,probs,meta,table,fam,br,mode):\n'+textwrap.indent(body,'    '),env)
decide=env['reviewed_decision']
report=load(RUN/'report.json');split=load(ROOT/pathlib.Path(report['split']))
features=torch.load(RUN/'features.pt',weights_only=True)
ocr={**load(ROOT/'.cache/cpu-vision/ocr.json'),**load(RUN/'ocr.json')}
extra_path=RUN/'text-v3-official/ocr-second-pass.json';extra=load(extra_path)
gemma=load(RUN/'crossread-phase1/gemma-transcriptions.json')
table=v3.load_official(RUN/'official-sku-codes.json')
models={'live':load(ROOT/'models/cpu-vision/metadata.json'),'v4':report}
sets={'validation':lambda r:r['split']=='validation',
      'fixedComparisonTest':lambda r:r['split']=='test' and r['origin']=='old' and not r.get('libraryReference'),
      'newClassTest':lambda r:r['split']=='test' and r['origin']=='new',
      'holdout2':lambda r:r['split']=='holdout2'}
results={};traces=[]
for model_name,meta in models.items():
    layer=heads(ROOT/'models/cpu-vision' if model_name=='live' else RUN,meta)
    for set_name,keep in sets.items():
        rows=[r for r in split['rows'] if keep(r)]
        with torch.no_grad():
            f=torch.stack([features[r['sha256']] for r in rows])
            probs={k:(layer[k][0](f)/layer[k][1]).softmax(1).numpy() for k in layer}
        tally={mode:collections.Counter() for mode in ['v3','v3+gemma','strict']}
        for i,r in enumerate(rows):
            easy=[tuple(x) for x in ocr.get(r['sha256'],[])]+[tuple(x) for x in extra.get(r['sha256'],[])]
            g=gemma[r['sha256']+p.PROMPT_HASH]
            fam=dict(zip(meta['families'],map(float,probs['familyHead'][i])))
            br=dict(zip(meta['brands'],map(float,probs['brandHead'][i])))
            decisions={mode:decide(easy,g,probs['head'][i],meta,table,fam,br,mode) for mode in tally}
            for mode,d in decisions.items():
                tally[mode]['samples']+=1;tally[mode]['accepted']+=bool(d['label'])
                tally[mode]['correct']+=bool(d['label']) and d['label']==r['label']
                tally[mode]['wrong']+=bool(d['label']) and d['label']!=r['label']
                tally[mode]['reason:'+d['reason']]+=1
            if model_name=='v4':
                d=decisions['v3+gemma']
                trace={'set':set_name,'image':r['relative'].replace('\\','/'),'path':r['path'],'sha256':r['sha256'],
                       'truth':r['label'],'easyLines':easy,'gemma':g,'decisions':decisions,
                       'partialIdentity':p.partial_identity(easy+p.gemma_lines(g)),
                       'reply':p.retake_reply(d['reason'],p.partial_identity(easy+p.gemma_lines(g))) if not d['label'] else None,
                       'visualTop1':meta['labels'][int(probs['head'][i].argmax())],
                       'topBrand':max(br,key=br.get),'topBrandScore':max(br.values()),
                       'topFamily':max(fam,key=fam.get),'topFamilyScore':max(fam.values())}
                traces.append(trace)
        for mode,t in tally.items():results.setdefault(model_name+'+'+mode,{})[set_name]=dict(t)
save('decision-traces.json',traces);save('replayed-summary.json',results)
claimed=load(RUN/'crossread-phase1/crossread-summary.json')['results']
diff=[]
for key,sets_ in results.items():
    for name,val in sets_.items():
        for k,value in val.items():
            if value!=claimed[key][name].get(k,0):diff.append([key,name,k,value,claimed[key][name].get(k,0)])
save('replay-verification.json',{'matchesPublishedSummary':not diff,'differences':diff,
    'branchSourceLines':[start+1,end],'branchSha256':hashlib.sha256(branch.encode()).hexdigest(),
    'secondPassFile':str(extra_path.relative_to(ROOT)),'networkCalls':0,'training':False})
rescues=[r for r in traces if r['decisions']['v3+gemma']['reason']=='gemma_rescue']
vetoes=[r for r in traces if r['decisions']['v3+gemma']['reason']=='gemma_veto']
save('rescue-cases-replayed.json',rescues);save('veto-cases-replayed.json',vetoes)
saved_cases=load(RUN/'crossread-phase1/retake-cases.json')
retake_diff=[]
for r in saved_cases:
    actual=next(x for x in traces if x['set']==r['set'] and x['image']==r['image'])
    for field in ['reason','partialIdentity','reply']:
        expected=actual['decisions']['v3+gemma']['reason'] if field=='reason' else actual[field]
        if r[field]!=expected:retake_diff.append([r['image'],field])
save('retake-replay-verification.json',{'cases':len(saved_cases),'differences':retake_diff})
print(json.dumps({'summaryDifferences':diff,'retakeDifferences':retake_diff,'rescues':len(rescues),'vetoes':len(vetoes)}))
for r in rescues:print(json.dumps({'set':r['set'],'image':r['image'],'truth':r['truth'],
    'baseReason':r['decisions']['v3']['reason'],'eRaw':r['decisions']['v3+gemma']['eRaw'],
    'eRawCodes':r['decisions']['v3+gemma']['eRawCodes'],'gPrinted':r['decisions']['v3+gemma']['gPrinted']},ensure_ascii=True))

# Synthetic counterexamples exercise the exact reviewed source branch with small inputs.
test_meta={'labels':['i5-12400','i5-12400F'],'policy':{'topK':1,'ocrMinConfidence':0.3,'allowFamily':False,'allowBrand':False,'enabled':True}}
def gs(*texts):return {'status':'ok','lines':[{'text':s,'legibility':'clear'} for s in texts]}
examples=[
    ('rescue_overrides_conflicting_raw_models',[('i5-12400',.99),('i5-12400F',.01)],gs('i5-12400F'),np.array([.01,.99]),test_meta,'v3+gemma'),
    ('rescue_ignores_conflicting_official_code',[('i5-12400F',.01),('SRL4X',.99)],gs('i5-12400F'),np.array([.01,.99]),test_meta,'v3+gemma'),
    ('gemma_outside_class_printed_model_not_vetoed',[('i5-12400F',.99)],gs('i5-12490F'),np.array([.01,.99]),test_meta,'v3+gemma'),
    ('gemma_partial_character_becomes_complete_base',[('i5-12400',.01)],gs('i5-12400?'),np.array([.99,.01]),test_meta,'v3+gemma'),
    ('disabled_policy_rescue',[('i5-12400F',.01)],gs('i5-12400F'),np.array([.01,.99]),{**test_meta,'policy':{**test_meta['policy'],'enabled':False}},'v3+gemma'),
    ('strict_drops_conflicting_raw_suffix',[('SRL5Y',.99),('i5-12400F',.01)],gs('SRL5Y'),np.array([.99,.01]),test_meta,'strict')]
synthetic=[]
for name,e,g,pr,me,mode in examples:
    d=decide(e,g,pr,me,table,{}, {},mode)
    synthetic.append({'name':name,'easy':e,'gemma':g,'policy':me['policy'],'mode':mode,'actual':d,
                      'expected':'reject rather than adopt an exact SKU'})
save('synthetic-decision-counterexamples.json',synthetic)
partials=[]
for name,ls in [('cross_engine_brand_and_family_conflict',[('AMD Ryzen 7',.95),('Intel Core Ultra 5',.95)]),
                ('two_amd_families_first_wins',[('AMD Ryzen 5',.95),('AMD Ryzen 9 9000 SERIES',.95)]),
                ('series_without_brand',[('13TH GEN',.9)]),
                ('unrelated_generation_combined_with_ryzen',[('AMD Ryzen 7',.9),('2ND GEN AMD 3D V-CACHE TECHNOLOGY',.9)])]:
    identity=p.partial_identity(ls);partials.append({'name':name,'lines':ls,'identity':identity,'reply':p.retake_reply('no_readable_sku',identity)})
save('synthetic-partial-counterexamples.json',partials)
print('SYNTHETIC',json.dumps([(x['name'],x['actual']['label'],x['actual']['reason']) for x in synthetic]))
