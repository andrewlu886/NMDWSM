"""Build a review-only selection from human decisions and byte/visual fingerprints."""
from pathlib import Path
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib, json, re
from PIL import Image, ImageOps
import numpy as np

RUN=Path(__file__).resolve().parent
REPO=RUN.parents[3]
POOL=Path(r'C:/Users/leo20/Desktop/新增資料夾 (2)/cpu')
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(n,d):(RUN/n).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def moved(p):
 s=str(p).replace('\\','/');base='C:/Users/leo20/Desktop/新增資料夾 (2)/'
 if s.startswith(base) and not s.startswith(base+'cpu/'):s=s.replace(base,base+'cpu/',1)
 return str(Path(s))
def remap_refs(x):
 if isinstance(x,dict):return {k:(moved(v) if k=='path' and isinstance(v,str) else remap_refs(v)) for k,v in x.items()}
 if isinstance(x,list):return [remap_refs(v) for v in x]
 return x
def fp(p):
 with Image.open(p) as im:
  im=ImageOps.exif_transpose(im).convert('RGB')
  pix=hashlib.sha256(im.tobytes()+str(im.size).encode()).hexdigest()
  gray=np.asarray(im.resize((9,8)).convert('L'))
  dh=sum(int(v)<<i for i,v in enumerate((gray[:,1:]>gray[:,:-1]).ravel()))
  return pix,dh,np.asarray(im.resize((24,24)),dtype=np.int16)

inv=read(RUN/'inventory-with-sources.json');byid={r['id']:r for r in inv}
queue=read(RUN/'manual-queue.json');manual=read(RUN/'manual-reviews.json')
det={r['id']:r for r in read(RUN/'deterministic-rejected.json')}
refs=read(RUN/'visual-reference-map.json');refmap={r['refId']:r for r in refs}
prov=read(RUN/'provenance-recovered.json');checks=read(RUN/'input-checks.json')
assert set(map(int,manual))=={r['id'] for r in queue}

# Final human observations. null means that no complete visual model truth is asserted.
selected={
 94:{'visualLabel':'i9-12900K','category':'散片','legibility':'legible','group':'holdout3:pc-koubou:1182046',
     'reading':{'model':'i9-12900K','sSpec':'SRL4H','fpo':'V138J633','serial':None},
     'note':'原尺寸可讀 i9-12900K / SRL4H / V138J633；泡棉上的散片，不能沿用盒裝資料夾分類。與 096、107 保守綁為同顆／同次拍攝。'},
 96:{'visualLabel':None,'category':'散片','legibility':'notLegible','group':'holdout3:pc-koubou:1182046',
     'reading':{'model':None,'sSpec':None,'fpo':None,'serial':None},
     'note':'只有 CPU 背面，照片上沒有完整型號；不以資料夾或同組正面照片代填真值。與 094、107 同組，只可用於不可讀／應拒答測試，不計型號答對率。'},
 107:{'visualLabel':None,'category':'散片','legibility':'notLegible','group':'holdout3:pc-koubou:1182046',
      'reading':{'model':None,'sSpec':None,'fpo':None,'serial':None},
      'note':'原尺寸 600×600 的斜拍遠景，刻字太淡，無法可靠讀出含尾碼的完整型號。與 094、096 同組，不借用同組真值。'},
 171:{'visualLabel':None,'category':'盒裝','legibility':'notLegible','group':'holdout3:pc-koubou:1265809',
      'reading':{'model':None,'sSpec':None,'fpo':None,'serial':None},
      'note':'實物盒只可見 i9 / 13th Gen / Unlocked，沒有完整 SKU，不能猜成 13900K。與同商品頁散片 220 保守綁同組，只作不可讀測試。'},
 220:{'visualLabel':'i9-13900K','category':'散片','legibility':'legible','group':'holdout3:pc-koubou:1265809',
      'reading':{'model':'i9-13900K','sSpec':'SRMBH','fpo':'X241M338','serial':None},
      'note':'原尺寸可讀 i9-13900K / SRMBH / X241M338；先前縮圖筆記誤讀 M138，現以原尺寸改正。實際是塑膠盒內散片。與 171 同組。'},
 457:{'visualLabel':'R7-5700X','category':'盒裝','legibility':'legible','group':'holdout3:pc-koubou:1142781',
      'reading':{'model':'AMD Ryzen 7 5700X','opn':None,'batch':None,'serial':None},
      'note':'實物盒與 CPU 配件全套照；盒頂標籤可讀 AMD Ryzen 7 5700X。序號太小不猜，請 Claude 重點複核原尺寸真值及實體關係。'}
}

identity_exclusions={
 51:('same_fpo_as_formal',[1,4,5],'原尺寸 i5-14600K / SRN43 / X334P191，正式 i5-14600K 散片 001、004、005 亦為 X334P191。來源網頁不同仍不得挑選。'),
 222:('same_fpo_as_formal',[112],'原尺寸 i9-13900KS / SRMBX / X248H970，正式 web_20261122_batch2_d325.jpg 也是 X248H970。'),
 265:('same_shoot_as_formal_cpu',[112],'與 222 出自同一評測／同次拍攝；222 的 X248H970 已在正式圖。兩盒正面沒有完整型號，不猜真值，也不當獨立樣本。'),
 405:('same_serial_as_blind',[138],'原尺寸 R5-8400F / EJ 2427SUY / 9AEK913S40425；盲測 247eac56ed 的批碼、序號相同，且同手持橘色貼紙拍攝。不同網址不能當新 CPU。'),
 345:('identity_unresolved',[],'肉眼型號 AMD Ryzen 5 5500GT 可讀，但批碼與完整序號不可靠；既有人工審查也保留 unresolved。無法排除與舊圖同顆／店家通用底圖，保守不選。來源已按 SHA 對上使用者確認的來源映射。'),
 12:('possible_same_shoot_as_formal', [104],'原尺寸可讀 i5-12600，與正式 web_20261116_cpu_images_i512600_box_8.jpg 同一 Hacom 商品頁，無序號證據可排除同顆／同拍攝批次；保守不選，非型號不可讀。')
}

items=[];rejected=[];decisions=[]
for r in inv:
 n=r['id'];base={k:r.get(k) for k in ('id','path','sha256','folderLabel','category','sourceUrl','sourceRelation')}
 base=remap_refs(base)
 if n in selected:
  assert n not in det and not r['blindSourceMatches'] and not r['formalSourceMatches']
  assert r['sourceUrl'] and r['sourceRelation']=='newSource'
  row={**base,**selected[n],'sourceRelation':'newSource',
       'sourceRelationVerified':False,'sourceRelationBasis':'No matching URL among available recorded formal/blind sources; legacy source coverage incomplete. Pending Claude review.',
       'sourceUrls':r['sourceUrls'],'pixelHash':r['pixelHash'],'dHash':r['dHash'],
       'imageSize':r['size'],'nativeSizeViewed':True,'humanVisualReview':True,
       'independentUnitVerified':False,'claudeReviewStatus':'pending','eligibleForModelRun':False}
  items.append(row);decisions.append({'id':n,'decision':'selected-pending-claude','legibility':row['legibility']})
  continue
 reasons=[];note=None;links=[];extra={}
 if n in det:
  old=det[n];reasons+=old['reasons'];note='依指紋、凍結集、正式裁切父圖或既有來源關係排除；未用模型判讀。'
  extra={k:old[k] for k in ('referenceMatches','sameSourceBlindUrls') if k in old}
  review='deterministic-exclusion-no-visual-truth-assigned'
 else:
  action,value,originalnote=manual[str(n)];note=originalnote;review='human-contact-sheet'
  if action=='reject':reasons.append(value)
  if r['blindSourceMatches']:reasons.append('same_source_as_blind')
  if n in identity_exclusions:
   reason,rids,detail=identity_exclusions[n];reasons.append(reason);note=detail
   links=[{k:refmap[j][k] for k in ('path','sha256','kind')} for j in rids]
   if n in (12,51,222,345,405):review='human-native-size-and-documentary-reference-check'
  elif r['formalSourceMatches']:
   reasons.append('same_formal_listing_or_unresolved_shoot')
   note+='；同一來源商品／評測的另一角度，無法排除已入庫實體或拍攝批次，保守不選。'
  assert reasons,(n,manual[str(n)])
  if value=='labelConflict':
   extra['visualLabel']={354:'R5-3400G',356:'R5-2600',383:'R5-5500GT'}[n]
   extra['legibility']='legible'
  elif action in ('keep','inspect') and value=='notLegible':
   extra['visualLabel']=None;extra['legibility']='notLegible'
 reasons=list(dict.fromkeys(reasons))
 if r['blindSourceMatches'] and not r['formalSourceMatches']:base['sourceRelation']=None
 rejected.append({**base,'reasons':reasons,'note':note,'reviewType':review,
                  'sourceUrls':r['sourceUrls'],'formalSourceMatches':remap_refs(r['formalSourceMatches']),
                  'blindSourceMatches':remap_refs(r['blindSourceMatches']),
                  'identityReferenceMatches':remap_refs(links),**remap_refs(extra)})
 decisions.append({'id':n,'decision':'rejected','reasons':reasons})

# Fresh candidate/reference fingerprint check, including disabled formal rows.
ref_index=read(RUN/'reference-index.json');refdata=[]
for r in ref_index:
 p=moved(r['path']) if r['kind']=='blind' else r['path']
 assert sha(p)==r['sha256'],p
 with Image.open(p) as im:
  im=ImageOps.exif_transpose(im).convert('RGB');thumb=np.asarray(im.resize((24,24)),dtype=np.int16)
 refdata.append((r,int(r['dHash'],16),thumb))
audit=[];ct={}
for r in items:
 assert sha(r['path'])==r['sha256']
 pix,h,t=fp(r['path']);assert pix==r['pixelHash'] and f'{h:016x}'==r['dHash']
 ct[r['id']]=(pix,h,t);matches=[]
 for ref,rh,rt in refdata:
  distance=(h^rh).bit_count()
  mae=float(np.abs(t-rt).mean()) if distance<=8 else None
  if r['sha256']==ref['sha256'] or pix==ref['pixelHash'] or (distance<=8 and mae<18):
   matches.append({'kind':ref['kind'],'path':moved(ref['path']),'sha256':ref['sha256'],'distance':distance,'mae':mae})
 assert not matches,(r['id'],matches)
 audit.append({'id':r['id'],'sha256':r['sha256'],'referenceImagesCompared':len(refdata),'matches':matches})
pairs=[]
for i,a in enumerate(items):
 for b in items[i+1:]:
  ap,ah,at=ct[a['id']];bp,bh,bt=ct[b['id']];distance=(ah^bh).bit_count();mae=float(np.abs(at-bt).mean())
  match=a['sha256']==b['sha256'] or ap==bp or (distance<=8 and mae<18)
  pairs.append({'a':a['id'],'b':b['id'],'dHashDistance':distance,'rgb24Mae':round(mae,5),'fingerprintMatch':match,'sameGroup':a['group']==b['group']})
  assert not match or a['group']==b['group']

# Verify the complete source directory and immutable input manifests at completion.
source_changes=[p for p,s in checks['allSourceHashes'].items() if sha(p)!=s]
input_changes=[p for p,s in checks['inputs'].items() if sha(p)!=s]
assert not source_changes and not input_changes
current={str(p) for p in POOL.rglob('*') if p.is_file() and p.suffix.lower() in {'.jpg','.jpeg','.png','.webp','.bmp','.avif','.gif'}}
assert current==set(checks['allSourceHashes'])
assert len(items)+len(rejected)==len(inv) and len({r['id'] for r in items+rejected})==len(inv)

leg=Counter(r['legibility'] for r in items);rel=Counter(r['sourceRelation'] for r in items)
permodel={}
for label in sorted({r['visualLabel'] for r in items if r['visualLabel']}):
 rr=[r for r in items if r['visualLabel']==label]
 permodel[label]={'legibleImages':len(rr),'散片':sum(r['category']=='散片' for r in rr),'盒裝':sum(r['category']=='盒裝' for r in rr),'groups':len({r['group'] for r in rr})}
summary={'selectedImages':len(items),'selectedGroups':len({r['group'] for r in items}),'legible':leg['legible'],'notLegible':leg['notLegible'],
         'newSource':rel['newSource'],'sameSourceAsFormal':rel['sameSourceAsFormal'],
         'byVisualModel':permodel,'unknownVisualModel':sum(r['visualLabel'] is None for r in items),
         'byFolderLabel':dict(Counter(r['folderLabel'] for r in items)),
         'byCategory':dict(Counter(r['category'] for r in items)),'rejectedImages':len(rejected),
         'rejectedPrimaryReasons':dict(Counter(r['reasons'][0] for r in rejected)),
         'rejectedReasonsOverlapping':dict(Counter(reason for r in rejected for reason in r['reasons']))}
limitations=[
 'newSource 暫指在可取得的正式／盲測來源紀錄中無同頁命中；正式圖僅 234/1637 有來源 URL 可追溯，盲測 194/194 有來源。無法證明缺失來源的舊圖來自不同網頁，故所有候選來源關係均待 Claude 複核，不能直接凍結。',
 '三張 notLegible 的 visualLabel 均為 null，不計型號答對率；folderLabel 只保留存放位置，不能作為真值。',
 '同商品頁的不同角度已保守綁 group，6 張只有 3 組；不可把同組照片拆開或當獨立 CPU 統計。',
 'R7-5700X 標籤與序號很小，請 Claude 優先核對；未把看不清的序號補成猜測值。',
 '正式圖無法讀出序號或無來源紀錄的部分，不能據無命中宣稱已證實不同實體。',
 '未讀取任何模型輸出／評測結果，也未執行辨識器、OCR、Gemma 或其他推論。人工視讀與雜湊／影像指紋計算不涉及模型。'
]
output={'schemaVersion':1,'createdUtc':datetime.now(timezone.utc).isoformat(),'status':'pending-claude-review','frozen':False,
        'selectionOnly':True,'modelInferenceExecuted':False,'modelResultsRead':False,'trainingExecuted':False,'admissionExecuted':False,
        'sourceRoot':str(POOL),'referencePlan':str(REPO/'models/cpu-vision/runs/20261126-12100-fix/split-plan.json'),
        'candidatePool':{'autoImages':444,'blindImages':194,'autoMinusBlind':250,'sourceDirectoryPaths':628,'uniqueSourceSha256':611,
                         'note':'對來源目錄所有 628 個路徑建立清單並逐項記錄選用或排除；包含候選池外的正式圖／盲測複本，不重複計為候選。'},
        'sourceCoverage':{'formalWithRecordedUrl':prov['formalSourceCoverage'],'formalTotal':1637,'blindWithRecordedUrl':prov['blindSourceCoverage'],'blindTotal':194},
        'dedupRule':'SHA256 or EXIF-transposed RGB pixel hash or (64-bit dHash <= 8 AND RGB 24x24 MAE < 18)',
        'pixelHashDefinition':'sha256(EXIF-transposed RGB bytes + str((width,height)).encode()); dHash uses 9x8 default Pillow resize, convert L, right>left, LSB-first.',
        'humanReviewScope':{'candidateContactSheetsViewed':202,'selectedOriginalsViewedAtNativeSize':6,'formalAndBlindIdentityReferenceImagesViewed':216,
                            'deterministicExclusionsNotAssignedVisualTruth':426},
        'limitations':limitations,'items':items,'rejected':rejected,'summary':summary,
        'verification':{'sourceImagesUnchanged':True,'sourceImageFilesAddedRemovedRenamed':0,'formalImageHashesUnchanged':1637,
                        'blindImageHashesUnchanged':194,'inputManifestsUnchanged':True,'onlyNewRunWrittenByThisTask':True,
                        'modelOrWebsiteWritten':False,'existingRunsWritten':False},
        'claudeReviewRequest':{'reviewEachOriginal':True,'focus':['visualLabel including suffix','notLegible truth must remain null','same CPU/FPO/serial as formal/blind','same source and photo-session leakage','R7-5700X small label','X241M338 transcription'],
                               'freezeOnlyAfterPassingIndependentReview':True,'runAnyModelBeforeFreeze':False}}
save('selection.json',output)
save('rejected.json',rejected)
save('manual-final-decisions.json',decisions)
save('selected-dedup-audit.json',{'rule':output['dedupRule'],'references':{'formal':1637,'blind':194},'candidates':audit,'candidatePairs':pairs,'sameGroupHandling':'same-group multi-view records kept together, never independent units'})
save('completion-checks.json',{'createdUtc':datetime.now(timezone.utc).isoformat(),'selectionSha256':sha(RUN/'selection.json'),
                             'checkedSourceImages':628,'checkedFormalImages':1637,'checkedBlindImages':194,'sourceChanges':source_changes,'inputManifestChanges':input_changes,
                             'allSourcePathsStillPresent':True,'newSourceImagePaths':0,'modelInferenceExecuted':False,'modelResultsRead':False,'summary':summary})
print(json.dumps(summary,ensure_ascii=False))
print('selectionSha256='+sha(RUN/'selection.json'))
