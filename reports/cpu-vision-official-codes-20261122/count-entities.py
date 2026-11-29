"""Read-only, traceable counts from the frozen v4 split and existing human readings.

Groups are estimates of distinct physical units, never exact CPU counts. Same FPO is
a conservative link, not proof of the same individual CPU. No pixels/models are run.
"""
import collections, hashlib, json, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parent
REPO=ROOT.parent.parent
RUN=REPO/'models/cpu-vision/runs'
SPLIT=RUN/'20261121-newbatch67/split-manifest-v4.json'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
labels=read(RUN/'20261122-train-v4/metadata.json')['labels']
rows=read(SPLIT)['rows']
sources=['20261121-newbatch67/legacy-train-review.json','20261121-newbatch67/legacy-valtest-review.json',
         '20261121-newbatch67/manifest-new67.json','20261121-topup8/manifest-topup8-claude.json',
         '20261122-topup2-website/manifest-batch2-claude.json']
evidence=collections.defaultdict(list)
for filename in sources:
    data=read(RUN/filename)
    assert isinstance(data,list),(filename,type(data))
    for r in data:
        sha=r.get('sha256')
        if sha:
            evidence[sha].append({'text':r.get('readText',r.get('claudeReading','')), 'source':filename,
                                  'entityGroup':r.get('entityGroup')})
used=[r for r in rows if r['split'] in ['train','validation','test','holdout2']]
parent=list(range(len(used)))
def find(i):
    while parent[i]!=i: parent[i]=parent[parent[i]];i=parent[i]
    return i
def union(a,b): parent[find(a)]=find(b)
keys={}; members=[]
for i,r in enumerate(used):
    ev=evidence[r['sha256']]
    text='\n'.join(x['text'] for x in ev).upper()
    # Only existing human readText/claudeReading. Never filenames, model labels, OCR guesses or notes.
    fps=sorted(set(re.findall(r'(?<![A-Z0-9])[A-Z]\d{3}[A-Z]\d{3}(?![A-Z0-9])',text) if r['label'].startswith(('i','Ultra'))
                   else re.findall(r'(?<![A-Z0-9])(?:19|20|21|22|23|24|25|26)\d{2}[A-Z]{3}(?![A-Z0-9])',text)))
    serials=sorted(set(re.findall(r'(?<![A-Z0-9])(?:9[A-Z0-9]{12}|F\d{6}W\d{5}|U\d[A-Z0-9]{9,13})(?![A-Z0-9])',text)))
    identities=['joint:'+r['jointGroup']]+['manual:'+x['entityGroup'] for x in ev if x.get('entityGroup')]+['serial:'+s for s in serials]
    for key in identities:
        tagged=(r['label'],key)
        if tagged in keys: union(i,keys[tagged])
        else: keys[tagged]=i
    members.append({'label':r['label'],'path':r['path'],'relative':r['relative'],'sha256':r['sha256'],'split':r['split'],
                    'jointGroup':r['jointGroup'],'recordedFpo':fps,'recordedSerial':serials,'identityEvidence':ev,
                    'hasManualIdentityEvidence':bool(fps or serials or any(x.get('entityGroup') for x in ev))})
# Same batch is a soft link. Preserve components with different recorded full serials.
fpo_components=collections.defaultdict(list)
for i,r in enumerate(members):
    for fpo in r['recordedFpo']:fpo_components[(r['label'],fpo)].append(i)
def component_serials(root):
    return {s for i,r in enumerate(members) if find(i)==root for s in r['recordedSerial']}
for key,ids in fpo_components.items():
    representatives=[]
    for i in ids:
        r=find(i)
        if r in [find(j) for j in representatives]:continue
        current=component_serials(r)
        for j in representatives:
            other=component_serials(find(j))
            if current and other and current.isdisjoint(other):continue
            union(i,j);break
        else:representatives.append(i)
groups=collections.defaultdict(list)
for i,r in enumerate(members):groups[find(i)].append(r)
clusters=[]
for idx,rs in enumerate(groups.values()):
    cluster={'id':f'unit-estimate-{idx:04d}','label':rs[0]['label'],'splits':sorted({x['split'] for x in rs}),
             'knownFpo':sorted({f for x in rs for f in x['recordedFpo']}),
             'knownSerial':sorted({s for x in rs for s in x['recordedSerial']}),
             'manualIdentityRecorded':any(x['hasManualIdentityEvidence'] for x in rs),'members':rs}
    clusters.append(cluster)
by_label=[]
for sku in labels:
    all_rows=[r for r in rows if r['label']==sku]
    admitted=[r for r in used if r['label']==sku]
    cs=[c for c in clusters if c['label']==sku]
    train=[c for c in cs if 'train' in c['splits']]
    native={s:len({r['jointGroup'] for r in admitted if r['split']==s}) for s in ['train','validation','test','holdout2']}
    by_label.append({'sku':sku,'physicalCpuCount':None,
        'physicalCpuCountStatus':'不能由現有紀錄確定精確顆數；以下為保守實體關聯群估計',
        'imagesOnDiskInManifest':len(all_rows),'admittedImages':len(admitted),'excludedImages':sum(r['split'] is None for r in all_rows),
        'admittedBySplit':dict(collections.Counter(r['split'] for r in admitted)),
        'originalJointGroupsBySplit':native,'trainEntityGroupEstimate':len(train),'allEntityGroupEstimate':len(cs),
        'trainGroupsWithIdentityRecord':sum(c['manualIdentityRecorded'] for c in train),
        'trainGroupsWithoutIdentityRecord':sum(not c['manualIdentityRecorded'] for c in train),
        'recordedDifferentFpoCount':len({f for c in cs for f in c['knownFpo']}),
        'recordedDifferentSerialCount':len({s for c in cs for s in c['knownSerial']}),
        'below20':len(train)<20,'estimatedNewTrainingGroupsTo20':max(0,20-len(train)),
        'below20AllSplits':len(cs)<20,'estimatedNewTotalGroupsTo20':max(0,20-len(cs)),
        'priority':'最優先：≤3 組' if len(train)<=3 else '補到至少20組',
        'groupIds':[c['id'] for c in cs]})
root=pathlib.Path('C:/Users/leo20/Desktop')/('cpu'+chr(0x8a13)+chr(0x7df4))
disk=[p for p in root.rglob('*') if p.suffix.lower() in ['.jpg','.jpeg','.png','.webp','.bmp']]
summary={'split':str(SPLIT.relative_to(REPO)),'splitSha256':hashlib.sha256(SPLIT.read_bytes()).hexdigest(),
    'imagesOnDisk':len(disk),'manifestImages':len(rows),'admittedImages':len(used),'excludedImages':len(rows)-len(used),
    'modelClasses':len(labels),'classesBelow20TrainingGroups':sum(r['below20'] for r in by_label),
    'minimumTrainingGroupEstimate':min(r['trainEntityGroupEstimate'] for r in by_label),
    'maximumTrainingGroupEstimate':max(r['trainEntityGroupEstimate'] for r in by_label),
    'classesBelow20AllGroups':sum(r['below20AllSplits'] for r in by_label),
    'maximumAllSplitGroupEstimate':max(r['allEntityGroupEstimate'] for r in by_label),
    'method':'沿用 v4 jointGroup，合併同型號人工 entityGroup／相同完整序號；相同 FPO 只作保守合併，已記錄不同完整序號的群不因同批號而合併。無識別資料的群組未獲證明是不同實體。',
    'exactPhysicalCpuCountsAvailable':False,
    'limitations':['沒有重新逐張看圖核實序號；相似度群組或不同賣家不證明不同 CPU。',
                  '同批號可有多顆；相同 FPO 的合併可能低估顆數。',
                  '缺 FPO/完整序號時，群組數也可能高估顆數；不得稱為準確實體顆數。',
                  '本清單忠實反映現有 v4 凍結資料；官方碼新發現的衝突與第47封待複核參考圖另待人工決定，未改原始 split。']}
cross=[c for c in clusters if len(c['splits'])>1]
for name,value in [('entity-count-summary.json',summary),('entity-counts-by-model.json',by_label),('entity-group-members.json',clusters),('possible-identity-links-across-splits.json',cross)]:
    (ROOT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
lines=['# 補圖清單：114 型號的實體關聯群（2026-11-22）','',
       f"圖片路徑：`{root}`；目前共 {len(disk)} 張，v4 manifest 收錄 {len(rows)} 張，其中可用 {len(used)} 張。",'',
       '以下不是圖片張數，也不是已證實的精確 CPU 顆數。現有資料沒有每張圖的完整實體序號，無法可靠報出每類精確顆數；改列可追溯的「實體關聯群估計」，並顯示尚缺識別證據的組數。', '',
       summary['method'],'','FPO 是批號，不是唯一序號。此清單只作補圖優先順序，不改訓練／測試分割，也不宣稱不同群組一定是不同顆。逐群圖片與原讀字在 entity-group-members.json。', '',
       f"114 類中有 {summary['classesBelow20TrainingGroups']} 類訓練群估計少於 20（範圍 {summary['minimumTrainingGroupEstimate']}–{summary['maximumTrainingGroupEstimate']} 組）；全 split 合計也有 {summary['classesBelow20AllGroups']} 類少於 20（最多 {summary['maximumAllSplitGroupEstimate']} 組）。收圖建議先看 ≤3 組的型號，實際收圖時以不同完整序號核對。",'',
       '## 優先補圖（訓練 ≤3 組）','',
       '| 型號 | 原 split 訓練群 | 保守訓練群估計 | 缺識別證據群 | 估計補到20所需新群 |','|---|---:|---:|---:|---:|']
for x in sorted(by_label,key=lambda x:(x['trainEntityGroupEstimate'],x['sku'])):
    if x['trainEntityGroupEstimate']<=3:lines.append(f"| {x['sku']} | {x['originalJointGroupsBySplit']['train']} | {x['trainEntityGroupEstimate']} | {x['trainGroupsWithoutIdentityRecord']} | {x['estimatedNewTrainingGroupsTo20']} |")
lines+=['','## 全部型號','',
        '| 型號 | 可用圖 | 原 split 訓練群 | 保守訓練群估計 | 缺識別證據群 | 全 split 群估計 | 已記錄不同完整序號 | 全 split <20 |','|---|---:|---:|---:|---:|---:|---:|---|']
for x in by_label:lines.append(f"| {x['sku']} | {x['admittedImages']} | {x['originalJointGroupsBySplit']['train']} | {x['trainEntityGroupEstimate']} | {x['trainGroupsWithoutIdentityRecord']} | {x['allEntityGroupEstimate']} | {x['recordedDifferentSerialCount']} | {'需補' if x['below20AllSplits'] else '已達20群'} |")
lines+=['','## 收圖建議','',
        '每顆 CPU 拍一張可讀完整型號／原廠碼的表面照，以及一張可讀完整序號的近照；保留原圖與來源。相同 CPU 的多角度放同組，保留測試實體，不移進 train。不同賣家的照片也可能是同一張素材，仍需雜湊、像素、近似及序號核對。','',
        f"另找到 {len(cross)} 個跨 split 的保守身份關聯群，見 possible-identity-links-across-splits.json；相同批號不代表同顆，需人工核對完整序號後才決定，這次沒有移動或排除任何圖片。",'',
        '官方碼新發現的 3 組對照錯誤，以及第 47 封參考圖疑點，應交由 Claude 複核後才建立下一個版本；本清單沒有自行改標或修改舊結果。']
(ROOT/'photo-collection-priorities.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True));print('PRIORITY',[(x['sku'],x['trainEntityGroupEstimate']) for x in by_label if x['trainEntityGroupEstimate']<=3]);print('CROSS_SPLIT_LINKS',len(cross))
