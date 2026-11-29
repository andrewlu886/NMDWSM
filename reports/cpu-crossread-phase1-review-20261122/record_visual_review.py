"""Record Codex's original-image spot checks; does not alter images or Claude's artifacts."""
import json,pathlib
OUT=pathlib.Path(__file__).resolve().parent
traces=json.loads((OUT/'decision-traces.json').read_text(encoding='utf-8'))
records=[]
rescue_checks=[
 ('i3-13100/散片/i3-13100_散片_053.jpg','i3-13100；SRMBU；X322L922。','原圖完整型號與救援結果一致。'),
 ('i3-13100F/盒裝/i3-13100F_盒裝_004.jpg','盒正面 i3-13100F、LGA1700；F 尾碼可讀。','原圖完整型號與救援結果一致。'),
 ('i9-12900/散片/i9-12900_散片_007.jpg','i9-12900；SRL4K；V207G380。','原圖完整型號與救援結果一致。'),
 ('R5-3400G/散片/R5-3400G_散片_007.jpg','AMD Ryzen 5 3400G；YD3400C5M4MFH。','原圖完整型號與救援結果一致。'),
 ('Ultra 5 225F/散片/Ultra 5 225F_散片_005.jpg','INTEL CORE ULTRA 5；225F；SRQD2。','原圖完整型號與救援結果一致。'),
 ('R7-7700X/盒裝/R7-7700X_盒裝_001.jpg','盒窗 CPU 印 AMD Ryzen 7 7700X；可讀 100-000000591。','原圖完整型號與救援結果一致。'),
 ('R9-7900X/盒裝/R9-7900X_盒裝_003.jpg','盒窗 CPU 印 AMD Ryzen 9 7900X；盒正面 9／7000 SERIES。','此圖救援結果對，但 EasyOCR raw 同時支持 7900 與 7900X；現行規則沒有處理這項歧義，不能以此圖對就推論規則安全。'),
 ('i5-14400F/散片/i5-14400F_散片_002.jpg','i5-14400F；SRN47；X431N887。','原圖完整型號與救援結果一致，涵蓋 EasyOCR 只靠低信心碼支援的情況。'),
 ('Ultra 9 285/散片/web_20261116_a285alt_0.jpg','INTEL CORE ULTRA 9；285；SRQD4；L451G685。','是 285，非 285K；救援正確。'),
 ('R5-5600XT/散片/R5-5600XT_散片_002.jpg','CPU 表面 AMD Ryzen 5 5600XT；XT 尾碼可讀。','原圖完整型號與救援結果一致。')]
for image,reading,note in rescue_checks:
 r=next(r for r in traces if r['image']==image)
 records.append({'type':'rescue','image':image,'path':r['path'],'sha256':r['sha256'],'set':r['set'],
                 'prototypeLabel':r['decisions']['v3+gemma']['label'],'codexReading':reading,
                 'verdict':'label-confirmed','note':note,'viewMethod':'single original via view_image(detail=original)'})
retakes=[
 ('R5-5500X3D/盒裝/R5-5500X3D_盒裝_003.jpg','AMD Ryzen 5 5500X3D 在盒貼完整可讀；另有 3.0 GHz Base。','wrong-visible-partial','原回覆誤稱 Ryzen 3。高信心文字中真正型號行的 5 被低分排除，長距離 regex 取到 3.0 GHz 的 3。'),
 ('R5-9600X/盒裝/R5-9600X_盒裝_006.jpg','盒上 Ryzen／大字 5／9000 SERIES；晶片小字不是判定系列所必需。','wrong-visible-partial','原回覆誤稱 Ryzen 9 9000 系列；Gemma 幻覺 AMD Ryzen 9 5900X，程式還把它與另一行 9000 SERIES 混成新身分。'),
 ('R9-9950X3D/盒裝/R9-9950X3D_盒裝_002.jpg','盒窗 CPU 印 AMD Ryzen 9 9950X3D；盒子大字 9、9000 SERIES。','wrong-visible-partial','原回覆誤稱 Ryzen 5 9000 系列；EasyOCR 的孤立 5 覆蓋了 Gemma 可讀的 Ryzen 9。'),
 ('R3-3200G/盒裝/R3-3200G_盒裝_001.jpg','盒上大字 3；貼紙 AMD Ryzen 3 3200G；盒上確實印 2ND GEN PROCESSOR。','wrong-visible-partial','原回覆誤稱 Ryzen 7 2 代，Ryzen 7 是 Gemma 誤讀。2 代屬盒上原文，這次不把它誤判為世代錯誤。'),
 ('R7-5700X/散片/R7-5700X_散片_001.jpg','盒貼 AMD Ryzen 7 5700X，晶片型號也相符。','wrong-hidden-partial','partialIdentity=Ryzen 3 錯；最終回覆目前只談尾碼，未將此錯誤系列顯示出來，但此結構化欄位不能交網站下游。'),
 ('R9-5900X/盒裝/R9-5900X_盒裝_003.jpg','盒貼 AMD Ryzen 9 5900X；晶片側轉也可見 5900X；盒貼含 3.7 GHz Base。','wrong-hidden-partial','partialIdentity=Ryzen 3 錯；目前回覆只談尾碼。長距離 regex 不應把 3.7 GHz 的 3 當系列。'),
 ('R9-7950X/盒裝/R9-7950X_盒裝_008.jpg','盒窗 CPU 明確為 AMD Ryzen 9 7950X；盒上 9／7000 SERIES。','false-veto-confirmed','Gemma 讀成 Ryzen 5 7600X，否決了正確的 v3 答案；不會直接輸出錯 SKU，但會降低涵蓋率。'),
 ('i7-14700/散片/i7-14700_散片_004.jpg','晶片印 i7-14700，但 S-spec 是 SRN3Z；官方表對應 i7-14700F。','correct-conflict-rejection','拒答正確，不選印字或碼其中一方。'),
 ('i7-13700KF/盒裝/i7-13700KF_盒裝_003.jpg','盒上 i7-13700KF、13TH GEN、Discrete Graphics Required，完整型號可讀。','safe-rejection-misleading-reason','因 visual_disagrees 拒答符合現有政策；但「還讀不到完整型號」不準確，應說文字核對未通過。裸回 13 代缺品牌錨點。'),
 ('R5-3600/盒裝/R5-3600_盒裝_007.jpg','盒上 Ryzen、大字 5、3RD GEN PROCESSOR。','partial-reply-confirmed','Ryzen 5 3 代是有原文支持的部分描述；沒有採用完整 SKU。'),
 ('i3-13100F/盒裝/i3-13100F_盒裝_040.jpg','盒上 Intel、Core、i3 清楚；右下型號較小。','partial-reply-confirmed','只回 Core i3、請補拍，沒有猜完整 SKU，恰當。')]
for image,reading,verdict,note in retakes:
 r=next(r for r in traces if r['image']==image)
 records.append({'type':'retake','image':image,'path':r['path'],'sha256':r['sha256'],'set':r['set'],
                 'prototypePartial':r['partialIdentity'],'prototypeReply':r['reply'],
                 'reason':r['decisions']['v3+gemma']['reason'],'codexReading':reading,'verdict':verdict,'note':note,
                 'viewMethod':'single original via view_image(detail=original)'})
(OUT/'visual-spot-checks.json').write_text(json.dumps(records,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print('VISUAL',len(records),'RESCUE',len(rescue_checks),'RETAKE',len(retakes))
