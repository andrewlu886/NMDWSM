"""Write an immutable human-readable pending-collection summary, no admissions."""
import html
import json
import sys
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
sys.dont_write_bytecode=True
from collect import OUT,DEST,PLAN,read,save_new,sha

status_path=sorted(OUT.glob('collection-status-v*.json'))[-1]
status=read(status_path)
assert all(r['trainable'] is False and r['split'] is None for r in status['rows'])
assert not any(r.get('claudeReviewStatus')=='pending' for r in status['rows'])
protected=read(OUT/'protected-after.json')
assert protected['changed']==[]
assert sha(PLAN)==status['baselineSha256']

reasons={
'Ultra 5 245':'評測與商品搜尋多為 245K／245KF；正確 245 候選是缺 S-spec／FPO 的模板，未找到額外可分組實拍。',
'i3-14100F':'店家圖缺 S-spec／FPO；找到的清楚實拍與既有 test 圖同底圖、同 X345Q271，已排除。其他來源多為整機或盒正面。',
'R5-5600XT':'多語商品／二手搜尋多混入 5600X；正確型號多只有盒正面，較佳用戶或二手照的來源受存取限制。',
'R7-5700':'評測、零售與二手搜尋多為 5700X／5700G 或無序號正面；Tradera／Computify 等較佳線索受 robots 或 429 限制。',
'R7-8700F':'已查零售與二手來源，多為散片或盒正面；999.md、Ardes 的盒照受存取限制，未找到可讀序號替代圖。',
'i9-12900K':'公開二手商品已下架，另查 PayMore 圖集只見 CPU／金色晶圓容器；未見可讀盒貼。其他線索多為正面商品圖。',
'i9-12900KS':'TweakTown 只見晶圓外盒；Carousell 圖集為裸片或其他型號盒正面，未找到合格 12900KS 盒貼。',
'i9-13900KS':'Mynavi 是盒正面與裸片；Carousell 缺有效商品圖片，其他零售圖亦無可讀盒貼。',
'R5-4600G':'零售、開箱與二手線索多為盒正面；Aukro／Computify 等替代來源受 robots／429 限制。',
'R5-5500':'三輪替換仍未通過：封條 SN 模糊；另一盒標籤過小；Shopee 來源進入流量驗證頁。另查 Alafaya 圖集無完整可讀 SN、Lancaster 回 429。',
'R5-5500X3D':'MercadoLivre 開窗圖被 Claude 駁回，序號無法唯一讀出；後續搜尋多為正面商品圖或存取受限來源。',
'Ultra 5 235':'零售、二手、多語搜尋多為盒正面，且常混入 225／230F；未找到正確 235 的可讀盒貼或開窗刻字。',
'Ultra 5 250KF Plus':'已確認搜尋正確的 KF Plus 型號，但所見公開零售照均為盒正面；未找到貼紙或開窗刻字實拍。',
'i9-12900':'非 K 型號的搜尋多混入 K／KF／F，或只有盒正面／散熱器；未找到可核對完整批號的盒貼。',
}
approved=[r for r in status['rows'] if r.get('countsTowardQuota')]
keys=[(r['model'],r['appearance'],r.get('entityGroup') or r.get('suggestedEntityGroup')) for r in approved]
assert len(keys)==len(set(keys))==24
assert sum(x['remaining'] for x in status['coverage'])==14
coverage=[]
for c in status['coverage']:
    coverage.append(dict(c,result='filled' if not c['remaining'] else 'not-found-in-checked-public-sources',reason=None if not c['remaining'] else reasons[c['model']]))
version=1
while (OUT/f'completion-summary-v{version:03d}.json').exists():version+=1
summary={'date':'2026-11-24','utc':datetime.now(timezone.utc).isoformat(),'pendingOnly':True,'trainingExecuted':False,
 'sourceStatus':str(status_path),'baselinePlan':str(PLAN),'baselineSha256':sha(PLAN),'formalRowsUnchanged':1531,
 'protectedFilesChecked':protected['checked'],'protectedChanged':[],
 'originalFilesRetained':sum(not r.get('derivedFrom') for r in status['rows']),
 'derivedFilesRetained':sum(bool(r.get('derivedFrom')) for r in status['rows']),
 'approvedGroups':24,'approvedBareGroups':sum(r['appearance']=='bare' for r in approved),'approvedBoxedGroups':sum(r['appearance']=='boxed' for r in approved),
 'remainingGroups':14,'unreviewedImages':0,'allTrainableFalse':True,'allSplitNull':True,'independentUnitVerified':False,
 'scopeNote':'本輪已查公開來源的結果，不宣稱所有網路來源均已窮盡；未找到項目不以模糊、模板或受限來源湊數。',
 'modelInferenceExecuted':False,'quotaIsAppearanceGroupsNotProvenPhysicalCpuCount':True,
 'searchAudit':'search-audit-v2.json','coverage':coverage,'approvedImages':approved,
 'statusCounts':dict(Counter(r['claudeReviewStatus'] for r in status['rows'])),
 'legacySideFindings':{'review':'claude-review-batch10.json','note':'Claude 記錄部分舊圖疑似誤標／改字；本輪只記錄，未更動任何舊圖。'}}
save_new(OUT/f'completion-summary-v{version:03d}.json',summary)
for c in coverage:
    folder=DEST/c['model']; folder.mkdir(parents=True,exist_ok=True)
    save_new(folder/f'pending_web_20261124_collection-result-v{version:03d}.json',{
      'pendingOnly':True,'trainable':False,'split':None,'independentUnitVerified':False,
      'summaryPath':str(OUT/f'completion-summary-v{version:03d}.json'),'coverage':c,
      'rows':[r for r in status['rows'] if r['model']==c['model']],
      'searchAudit':str(OUT/'search-audit-v2.json')})

e=lambda v:html.escape(str(v))
parts=['<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
 '<title>CPU 待審收圖結果 · 2026-11-24</title><style>body{font:16px/1.6 system-ui,"Microsoft JhengHei",sans-serif;color:#172033;background:#f5f7fa;margin:0}main{max-width:1250px;margin:auto;padding:30px}h1{font-size:28px}h2{margin-top:32px}table{border-collapse:collapse;width:100%;background:white;margin:14px 0}th,td{padding:11px 12px;text-align:left;vertical-align:top;border-bottom:1px solid #dce2ea}th{background:#e9eef5}small{color:#5b6473}a{color:#1558a6}code{font-size:13px;overflow-wrap:anywhere}.stats{display:flex;flex-wrap:wrap;gap:14px}.stat{background:white;padding:14px 22px;border-radius:9px}.stat b{display:block;font-size:25px}.ok{color:#14633c}.gap{color:#8d4012}</style><main>',
 '<h1>CPU 待審收圖結果</h1><p>2026-11-24 · 已完成 13 批 Claude 複審。只收集待審，沒有入庫或訓練。</p>',
 '<div class="stats"><div class="stat">裸片<b>19／21 組</b></div><div class="stat">盒裝<b>5／17 組</b></div><div class="stat">通過<b>24／38 組</b></div><div class="stat">本輪未找到<b>14 組</b></div></div>',
 '<p>同原圖、裁切與同 FPO／序號不重複計組；組數不是已證實的不同實體 CPU 顆數。全部 <code>trainable=false</code>、<code>split=null</code>；未執行本地模型推論。</p>',
 '<p class="ok">1531 列正式基底未變；4911 個受保護檔案 SHA 核對無變更。所有下載原檔保留，裁切由 Claude 產生，Codex 另驗 SHA、逐像素區域相等及全庫去重。</p>']
for appearance,title in [('bare','裸片'),('boxed','盒裝')]:
    parts.append(f'<h2>{title}：本輪未找到的項目</h2><table><thead><tr><th>型號</th><th>還缺幾組</th><th>已查來源與未通過原因</th></tr></thead><tbody>')
    for c in coverage:
        if c['appearance']==appearance and c['remaining']:
            parts.append(f'<tr><td>{e(c["model"])}</td><td>{c["remaining"]}</td><td>{e(c["reason"])}</td></tr>')
    parts.append('</tbody></table>')
parts.append('<p><small>這是已查公開來源的結果，不是「所有網路來源已窮盡」的宣稱。對登入、驗證、robots 禁止與流量限制均未繞過。Shopee 已下載後才在瀏覽器發現來源限制的一張亦被排除、保留原檔。</small></p>')
for appearance,title in [('bare','裸片'),('boxed','盒裝')]:
    parts.append(f'<h2>{title}：Claude 通過的待審清單</h2><table><thead><tr><th>型號</th><th>FPO／序號</th><th>保存檔</th><th>SHA-256</th><th>來源</th></tr></thead><tbody>')
    for r in sorted(approved,key=lambda r:r['model']):
        if r['appearance']!=appearance:continue
        rd=r.get('reading',{}); ident=rd.get('serial') or rd.get('sn') or rd.get('fpo') or rd.get('batch') or r.get('entityGroup')
        kind='裁切圖' if r.get('derivedFrom') else '原圖'
        parts.append(f'<tr><td>{e(r["model"])}</td><td>{e(ident)}</td><td><a href="{e(Path(r["path"]).as_uri())}">{kind}</a><br><small>{e(Path(r["path"]).name)}</small></td><td><code>{e(r["sha256"])}</code></td><td><a href="{e(r["sourceUrl"])}">公開來源</a></td></tr>')
    parts.append('</tbody></table>')
parts.append('<h2>紀錄</h2><p>完整 SHA／像素 hash／dHash、來源、分組、裁切與駁回原因保存在各型號的最新版 pending JSON，以及本報告旁的 completion-summary、collection-status 與 search-audit JSON。原始下載／審查版本均保留。</p>')
parts.append('<p>去重以 SHA、EXIF 正規化 RGB 像素相等，或 dHash≤8 且 24×24 RGB MAE&lt;18 判定；另以刻字及同型號舊圖目視核對補捉縮放、裁切與改字底圖。通過清單沒有正式庫的指紋重複命中。</p>')
parts.append('<p><small>附帶舊圖疑似誤標記錄見 claude-review-batch10.json；未改舊圖、舊 runs、模型或網站。未刪檔、未安裝、未 commit／push。</small></p></main></html>')
htmlpath=OUT/f'collection-overview-v{version:03d}.html'
with htmlpath.open('x',encoding='utf-8') as f:f.write('\n'.join(parts))
print(json.dumps({'summary':str(OUT/f'completion-summary-v{version:03d}.json'),'html':str(htmlpath),'groups':24,'remaining':14,'reviewPending':0}))
