"""Finalize review-only collection. No models, image edits or existing-file writes."""
from pathlib import Path
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import hashlib,json,random,shutil
from urllib.parse import urlsplit
import numpy as np
import selection_builder as s
import collect as c
R=c.RUN

def main():
 assert not (R/'selection.json').exists(),'Never overwrite existing selection'
 allrows,readings,excluded,pool=s.inputs()
 draft=c.read(R/'draft-selection.json');seed=draft['randomSeed']
 selected=[r for r in draft['items'] if r['id'] not in excluded]
 poolmap={r['id']:r for r in pool};selected=[poolmap[r['id']] for r in selected]
 assert len(selected)>=100
 # Randomize review order after the pre-recorded model/category capped sampling.
 random.Random(seed).shuffle(selected)
 refs=c.read(R/'reference-fingerprints.json');rt=np.load(R/'reference-thumbs.npz')['thumbs']
 audit=[];fresh=[];thumbs=[]
 for r in selected:
  f,t=c.fp(r['cachePath']);assert all(f[k]==r[k] for k in ['sha256','pixelHash','dHash','size'])
  matches=[];nearest=[]
  for j,ref in enumerate(refs):
   dist=(int(f['dHash'],16)^int(ref['dHash'],16)).bit_count()
   if f['sha256']==ref['sha256'] or f['pixelHash']==ref['pixelHash'] or dist<=8:
    mae=float(np.abs(t-rt[j]).mean())
    match=f['sha256']==ref['sha256'] or f['pixelHash']==ref['pixelHash'] or (dist<=8 and mae<18)
    detail={'path':ref['path'],'sha256':ref['sha256'],'dHashDistance':dist,'rgb24Mae':mae,'shaEqual':f['sha256']==ref['sha256'],'pixelEqual':f['pixelHash']==ref['pixelHash']}
    nearest.append(detail)
    if match:matches.append(detail)
  assert not matches,(r['id'],matches)
  fresh.append(f);thumbs.append(t)
  audit.append({'id':r['id'],'referencesCompared':len(refs),'matches':matches,'dHashWithin8Candidates':nearest})
 mutual=[]
 for i,a in enumerate(fresh):
  for j in range(i):
   b=fresh[j];dist=(int(a['dHash'],16)^int(b['dHash'],16)).bit_count()
   if a['sha256']==b['sha256'] or a['pixelHash']==b['pixelHash'] or dist<=8:
    mae=float(np.abs(thumbs[i]-thumbs[j]).mean())
    if a['sha256']==b['sha256'] or a['pixelHash']==b['pixelHash'] or (dist<=8 and mae<18):mutual.append({'a':selected[i]['id'],'b':selected[j]['id'],'dHashDistance':dist,'rgb24Mae':mae})
 assert not mutual,mutual
 counts=Counter(r['visualLabel'] for r in selected);uc=Counter(r['unitGroup'] for r in selected)
 assert max(counts.values())<=4 and max(uc.values())<=2
 # All destination paths preflighted before the first byte is copied.
 for r in selected:
  p=c.DEST/r['visualLabel']/r['category']/f"holdout4_20261128_{r['id']}_{r['sha256'][:10]}{Path(r['cachePath']).suffix.lower()}"
  assert not p.exists(),f'Destination conflict: {p}'
  r['path']=str(p)
 copy=[];items=[]
 for r in selected:
  p=Path(r['path']);p.parent.mkdir(parents=True,exist_ok=True)
  with Path(r['cachePath']).open('rb') as src,p.open('xb') as dst:shutil.copyfileobj(src,dst)
  assert c.sha(p)==r['sha256']
  copy.append({'id':r['id'],'sourceCachePath':r['cachePath'],'path':str(p),'sha256':r['sha256'],'bytes':p.stat().st_size,'copyMethod':'exclusive-create byte copy','reencoded':False})
  identity=r['unitReading'];hasid=bool(identity.get('serial') or (not r['visualLabel'].startswith('R') and identity.get('fpoOrBatch')))
  items.append({
   'id':r['id'],'path':str(p),'sha256':r['sha256'],'pixelHash':r['pixelHash'],'dHash':r['dHash'],'size':r['size'],
   'label':r['visualLabel'],'visualLabel':r['visualLabel'],'folderLabel':r['model'],'category':r['category'],'legibility':'legible',
   'unitGroup':r['unitGroup'],'group':r['unitGroup'],'independentUnitVerified':False,
   'unitIdentityBasis':'readableSerialOrIntelFpo' if hasid else 'sourcePageProvisionalUnit',
   'reading':r['reading'],'unitReadingFromSamePageViews':identity,'humanReadingRecord':r['humanReadingRecord'],
   'sourceUrl':r['sourceUrl'],'imageUrl':r['imageUrl'],'sourceRelation':'newSource','sourceRelationVerified':False,
   'sourcePageVerified':r.get('sourcePageVerified',False),'imageToPageMatchVerified':r.get('imageToPageMatchVerified',False),
   'sourceVerificationMethod':r.get('sourceVerificationMethod'),'canonicalSourceKey':s.canonical(r['sourceUrl']),
   'dedup':{'referencesCompared':len(refs),'referenceFingerprintMatches':[],'selectedMutualMatches':[],'documentaryIdentityMatches':[],
            'sameModelVisualReferenceScreen':'reference-atlas-index.json; 39 sheets viewed; readable identities compared and suspicious cases opened at native size; unresolved old identities remain a limitation'},
   'qualityReview':{'actualPhysicalCpuOrBoxPhoto':True,'completeModelHumanReadable':True,'noVisibleDigitalOverlayOrWatermark':True,'noVisibleManipulation':True,'notLogoOnlyOrIllustration':True,'authenticityForensicallyProven':False},
   'note':r['note'],'claudeReviewStatus':'pending','frozen':False,'eligibleForModelRun':False,'trainable':False,'split':None,'modelInferenceExecuted':False,'reencoded':False
  })
 ids={r['id'] for r in items}
 rejected=[]
 for rid,r in sorted(allrows.items()):
  if rid in ids:continue
  detail=excluded.get(rid)
  if detail is None:
   if r.get('dedup',{}).get('matches'):detail={'reason':'referenceFingerprintMatch','matches':r['dedup']['matches']}
   elif rid in readings:detail={'reason':'randomizedModelOrUnitCap','note':'合格池分層抽選後未選；不是根據模型結果排除'}
   else:detail={'reason':'notHumanQualifiedForSelection','note':'未進入原尺寸完整型號通過名單；包括其他角度、背面、配件、品質不合格或未完成可靠讀字。不得直接當 notLegible 真值。'}
  rejected.append({'id':rid,'cachePath':r['cachePath'],'sha256':r['sha256'],'candidateLabelFromPage':r['model'],'sourceUrl':r['sourceUrl'],**detail})
 bylabel=[]
 for label in c.read(R/'baseline.json')['labels']:
  rows=[r for r in items if r['label']==label]
  bylabel.append({'label':label,'散片':sum(r['category']=='散片' for r in rows),'盒裝':sum(r['category']=='盒裝' for r in rows),'total':len(rows),'unitGroups':len({r['unitGroup'] for r in rows})})
 idgroups={r['unitGroup'] for r in items if r['unitIdentityBasis']=='readableSerialOrIntelFpo'}
 stats={'downloadedImages':len(allrows),'humanReadableRecords':len(readings),'qualifiedPoolAfterFinalExclusions':len(pool),'selected':len(items),'legible':len(items),'notLegible':0,
  'labelsCovered':len(counts),'metadataLabels':len(bylabel),'byCategory':dict(Counter(r['category'] for r in items)),
  'unitGroupsProvisional':len(uc),'groupsWithReadableIdentityField':len(idgroups),'physicallyIndependentUnitsConfirmed':None,
  'newSourceRecordedPageKeys':len(items),'sameSourceAsFormalRecordedPageKeys':0,'uniqueSourcePages':len({r['canonicalSourceKey'] for r in items}),
  'sourceHostImages':dict(Counter(urlsplit(r['sourceUrl']).netloc.removeprefix('www.') for r in items)),
  'byLabel':bylabel,'rejectedDownloadedImages':len(rejected),'maxImagesPerModel':max(counts.values()),'maxImagesPerUnitGroup':max(uc.values())}
 missing=[{'label':r['label'],'reason':'本輪沒有選入合乎可讀、實物、新頁面與嚴格去重門檻的候選；不代表已窮盡所有網站。','散片':r['散片'],'盒裝':r['盒裝']} for r in bylabel if r['total']==0]
 limitations=[
  '正式1637列僅234張可追溯來源URL；blind194/194有URL。newSource僅表示在可得舊URL紀錄無同頁命中，不能證實1403張無網址正式圖的來源完全獨立。',
  'unitGroup 是待 Claude 核對的保守分組，不等於已證實不同實體CPU數。Intel FPO為批號；AMD用序號分組，不用OPN或批碼當獨立個體。無可靠序號的照片以商品頁暫分組。',
  '部分小字轉錄帶有原始人工筆記中的疑點，請逐張重核；完整型號均為人眼判讀，沒有依商品標題填真值。',
  '來源以PayMore公開實拍庫存較多，並非自然分布隨機網路樣本；隨機性只用於合格池內型號/類別配額和審查順序，不能據此宣稱無偏估計所有網站。',
  '原下載bytes保留；未裁切、調色、去浮水印或重新編碼。人眼未見造假不等於法證證明原照從未編輯；CPU/盒面原生商標及部分實體展示架標誌不是後製浮水印，請Claude按使用者最新LOGO限制再核。',
  'Yahoo來源遇429即停止該網站；登入、驗證或403頁沒有繞過，缺少型號和來源限制均不放寬。',
  '依使用者最新要求全部選可讀；#257的20至30張不可讀配額已被後續使用者指令取代。'
 ]
 c.save(R/'selected-dedup-audit.json',{'method':{'sha256':True,'pixelHash':'EXIF transpose RGB bytes + str(size)','dHash':'9x8 RGB resized then L; right > left; LSB64','nearDuplicate':'dHash <= 8 AND mean absolute difference of 24x24 RGB < 18'},'referencePaths':len(refs),'candidateChecks':audit,'selectedMutualMatches':mutual,'mutualPairsCompared':len(items)*(len(items)-1)//2,'manualAdditionalExclusionsRecord':'manual-rejected-04.json','trainingOrOcrExecuted':False})
 c.save(R/'copy-ledger.json',copy)
 c.save(R/'qualified-pool-v002.json',{'items':pool,'exclusions':excluded,'purpose':'Final human screening before Claude review; no model output used'})
 c.save(R/'rejected.json',rejected)
 c.save(R/'missing-labels.json',missing)
 c.save(R/'counts-by-label.json',bylabel)
 c.save(R/'randomization-final-record.json',{'seed':seed,'originalProtocol':'randomization-protocol.json','draft':'draft-selection.json','finalHumanExclusions':'manual-rejected-04.json','method':'Keep original capped draw, remove final human identity conflicts without replacement, then seeded shuffle review order. No inference or model results used.','selectedIds':[r['id'] for r in items]})
 c.save(R/'selection.json',{'createdUtc':datetime.now(timezone.utc).isoformat(),'task':'CPU holdout4 new-source photograph collection; pending independent review','status':'pendingClaudeReview','frozen':False,'eligibleForModelRun':False,'trainingExecuted':False,'modelInferenceExecuted':False,'userOverrides':['all selected images human-readable','both loose and boxed photos','randomness after quality gating; no manipulated/overlay-logo/illustrative images'],'items':items,'stats':stats,'limitations':limitations,'missingLabelCount':len(missing),'rejectedFile':'rejected.json','randomizationRecord':'randomization-final-record.json'})
 # Existing files are only read/hashed. Any change is reported, never repaired by touching them.
 before=c.read(R/'protected-before.json');paths=list(before)
 with ThreadPoolExecutor(max_workers=4) as poolx:after=dict(zip(paths,poolx.map(lambda p:c.sha(p) if Path(p).exists() else None,paths)))
 changes=[{'path':p,'before':v,'after':after[p]} for p,v in before.items() if after[p]!=v]
 c.save(R/'protected-after.json',after)
 c.save(R/'completion-checks.json',{'selectionSha256':c.sha(R/'selection.json'),'copiedImages':len(items),'allCopyHashesMatch':all(c.sha(r['path'])==r['sha256'] for r in items),'referencePaths':len(refs),'protectedFiles':len(before),'protectedChangeCount':len(changes),'protectedChanges':changes,'candidateVsReferenceMatches':0,'selectedMutualMatches':0,'modelInferenceExecuted':False,'trainingExecuted':False,'frozen':False})
 lines=['# Holdout4 待審照片數量','', '| 型號 | 裸片（散片） | 盒裝 | 合計 | 暫定組數 |','|---|---:|---:|---:|---:|']
 for r in bylabel:lines.append(f"| {r['label']} | {r['散片']} | {r['盒裝']} | {r['total']} | {r['unitGroups']} |")
 lines+=['',f"總共 {len(items)} 張；全部 legible。暫定 {len(uc)} 組，其中 {len(idgroups)} 組有可讀身份欄位；尚未證明實體獨立性。",'', '來源與分組限制見 selection.json。只待審，尚未凍結、未跑模型。']
 with (R/'counts-by-label.md').open('x',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
 print(json.dumps({'stats':{k:v for k,v in stats.items() if k!='byLabel'},'selectionPath':str(R/'selection.json'),'selectionSha256':c.sha(R/'selection.json'),'protectedChanges':len(changes)},ensure_ascii=False),flush=True)

if __name__=='__main__':main()
