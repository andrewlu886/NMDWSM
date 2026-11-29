# 8個稀少型號補圖交付

依AI Bridge第36封，新增17張原圖：R7-5700三張，其餘7型號各兩張。完整來源JSON位於 `C:\Users\leo20\Desktop\cpu訓練\圖片來源_2026-11-21_補圖8型號.json`，各型號資料夾亦附該類來源JSON。原始下載位元未修改。

| 型號 | 新圖／新來源群組 | 既有核實訓練來源 | 合併候選來源群組 |
|---|---:|---:|---:|
| R7-5700 | 3 | 0 | 3 |
| R5-5600XT | 2 | 1 | 3 |
| R7-9850X3D | 2 | 1 | 3 |
| Ultra 9 285K | 2 | 1 | 3 |
| i9-12900K | 2 | 1 | 3 |
| Ultra 5 225 | 2 | 1 | 3 |
| Ultra 5 235 | 2 | 1 | 3 |
| Ultra 5 250K Plus | 2 | 1 | 3 |

以上是來源群組候選，尚未切split，不代表每類有3個可訓練群組。依完整型號直接目視核對，能讀的OPN/S-spec另與原廠對照；無法可靠讀出的序號留空或明示只來自刊登文字。不同賣家可作本次協議的獨立來源依據，FPO只記為批號，未當唯一序號。Intel完整ATPO未解碼。

對全部1469張既有圖及新圖兩兩比對：SHA-256、轉正RGB像素雜湊、dHash<=8且24×24 RGB平均絕對差<18，17張收錄候選皆無匹配。此規則不能保證找出所有裁切／跨站同顆照片，Claude仍需做新舊聯合分組。

`source-manifest.json`為主來源清單；`codex-visual-readings.json`保留逐張讀字；`official-evidence.json`為原廠對照；`similarity-audit.json`含所有下載候選的比對；`rejected-candidates.json`列6張排除及1張下載失敗候選；`verification.json`證明舊1469張及現行模型等9個檔案雜湊不變。

全部新圖trainable=false、Claude review=pending，交Claude依B階段逐張複審，再規劃新版本聯合分組及split。沒有執行integration_split.py、沒有安裝套件、沒有開始D訓練。未變更使用者尚未決定的驗證／測試全面審圖及序號遮碼政策。
