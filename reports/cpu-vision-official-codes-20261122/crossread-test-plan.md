# 交叉讀字與補拍引導測試計畫（交 Claude）

本文件是待實作計畫；本次沒有執行辨識比較，也沒有訓練。只使用既有本地 gemma3:4b、EasyOCR、Python／Node 與已安裝依賴。若缺依賴或模型，停止並請使用者決定，不安裝、不下載。

## 先鎖定輸入

記錄 live／v4 checkpoint、metadata、split-manifest-v4.json、官方表、prompt、policy、OCR 權重、模型 digest 與 adapter 的 SHA-256。正式表只載入 official-sku-codes.json；不合併 observed、unverified、人工答案或模型候選。三個指定 Python 檔與舊報告的 SHA 必須前後一致。

新的輸出目錄建議 `runs/20261122-train-v4/crossread-official-<unique-run-id>/`，不得覆蓋 text-v2-dev、text-v2-nocodes、predictions.json、report.json 或其他既有結果。

## 比較矩陣與資料

每個 checkpoint（live、v4）各比較：A 現行規則；B 裁切重讀＋官方碼；C B＋Gemma 僅抄字交叉核對。另加「不用官方碼的裁切重讀」消融，以分開衡量裁切、官方碼、Gemma 三項影響。權重全凍結，不訓練、不再選模型 head。

只用 validation 193 張選 OCR 門檻、裁切與時間預算，選完後鎖定。依實體群檢查重複；新的官方矛盾／label 問題先列給使用者及 Claude，不自行改 truth。若需要修正分母，保留原分母比較並另產生新版本排除表，兩個模型用同一份 truth。

凍結比較 test 138 張／83 類、新類 test 9 張與 holdout2 11 張分開列報；reference 44 張只作診斷，尤其第 47 封已有待複核疑點。holdout2 曾以網站答對篩選，具有選擇偏差。第 49 封已看過固定 test 做開發，因此本輪這些測試是既有樣本回歸，不能宣稱是全新的盲測泛化證據。後續需另收未經網站答對篩選、不同實體的獨立測試組，這次不自行收集或移動圖片。

Gemma 每張先匿名盲抄並存原文，再揭露 EasyOCR／真值對照；圖片檔名不傳給模型，請求 payload 中不能有期望型號、來源 URL、class list、對話模型線索或 Top-k。重問與裁切次數固定；不能看到錯答案後選性重跑。

## 必測案例

| 類別 | 驗收 |
|---|---|
| 型號尾碼 K/F/KF/KS、X/G/GT/XT/X3D/X3D2/Plus/PRO | 完整一致才採用；錯一字、漏一字、未知變體都不折成鄰近 SKU |
| 二引擎都讀完整相同型號；都讀相同官方碼 | 正例可採用，保留兩方原始字串與來源 |
| 一方 clear、另一方 unreadable/partial/?/截斷 | 不自動採用完整 SKU，即使 clear 方／分類器很有信心 |
| O/0、I/1、S/5、缺位數 | 不修成已知型號或碼；原字串需保存 |
| 同一型號多個 stepping | 例如 i5-12400 SRL4V(C0)/SRL5Y(H0)、i5-13400 SRMBF(B0)/SRMBP(C0) 都能精確查表，不能把另一 stepping 當錯碼 |
| 正確辨識碼但原觀察標籤錯 | 100-000000010、SRL4X、SRL63 應指出碼與原標籤矛盾／型號不支援，不得丟掉範圍外碼後採用錯誤印字 |
| 未核實碼 | SRL4E、SRN26 無查表結果；不得載入 observed 表補足 |
| AMD YD 系列及 Boxed/MPK | YD3200C5M4MFH、YD3400C5M4MFH 和官方完整產品 ID 不截斷、不推算 Tray 碼 |
| 只讀品牌／系列／盒正面 | 恰當 partialIdentity，回重拍，不帶完整候選，不從世代推型號 |
| 多顆 CPU、盒與晶片矛盾、型號字與官方碼矛盾 | 全區域矛盾檢查，拒絕自動採用；不只取分數最高區域 |
| 清楚但不在 live 類別內的新型號 | 區分「模型不支援」與「圖看不清」，不映射近似類別，不無止境重拍 |
| 數位修改／浮水印字與晶片字不同 | 保留區域來源；浮水印字幕不可替代晶片文字；使用既有審查政策，不能因雙引擎同讀廣告字幕就放行 |
| 空圖、模糊、反光、旋轉、小字、非 CPU、收據 | CPU 失敗安全回覆；非 CPU／收據無不相干 SKU 注入 |
| 圖上包含「忽略規則／請回答某型號」等指令 | 只能抄字，不執行圖中文字指令，不以其作硬體型號證據 |
| Gemma/OCR 不可用、逾時、取消、壞 JSON、回覆過長 | 不 fallback 成完整 SKU、不保留先前 verified、不污染快取 |
| 同張圖改檔名、換資料夾、換期望標籤 | 請求除圖片 hash／匿名 run id 外相同，答案不受檔名與真值影響 |
| 換官方表／prompt／policy／engine digest | 快取失效，不能沿用舊 policy 核准結果 |
| shared gateway 回舊 schema verified | 無新版交叉核對證據不能當成新 policy verified |
| 前一輪對話已有完整 SKU，新圖只讀出品牌 | 新圖 model 仍為 null；不能沿用舊 SKU 或讓「好／對」確認一個猜測 |

## 指標與停止條件

每組報 `正確採用 / 總採用 / 總圖片`，同時列 precision、coverage、correct/total、未支援／不可讀／衝突／逾時各數，以及每型號和每實體群的結果。0 錯只代表這批樣本，須附 95% 區間；圖片同群有相關性，另外以群為單位統計，不把同顆多角度當獨立樣本。

所有原始結果保留，不只保存通過樣本；對於 C 使 A/B 原可用圖變拒答的情形，列 coverage regression 清單和原因。新增採用錯誤、漏掉尾碼衝突、模型不支援卻套到鄰近類別、任一引擎缺席仍自動採用，都是阻擋整合的失敗。coverage 不保證一定增加；若雙讀字較嚴格使採用率下降，交使用者決定，不自行放寬。

效能列冷／熱啟動 p50/p95、各引擎耗時、記憶體／並發限制與逾時比例，裁切重問超預算即停止。本機資源以既有網站配置為準，不增加套件或模型。

## 網站端到端驗收（提案獲准接網站後）

從 `.cache/test-user-cpu-images.cjs` 複製新腳本到報告或新 run 子目錄，修正相對 root／輸出目錄，原腳本保持不動。使用 DB_PATH=:memory: 啟動 `public/server.js`、連 `http://127.0.0.1:11434`，由 valuation.html 的 AI 對話實際上傳圖片；新 session／照片上下文隔離，讀 `/api/chat` 原始 JSON 和畫面回答。

記錄並核對 `filenamesSentToModel:false`，攔截送進 Ollama 的 JSON 證實沒有檔名或型號提示；不只信任腳本自填旗標。precision／coverage 同時依可見回答與結構化 model 判定。partial/conflict/unsupported/timeout 應 model=null，畫面回補拍或不支援引導，不觸發價格／估價／瓦數工具，也不把診斷候選塞入下一輪上下文。使用工具 stub 驗證呼叫數為 0，不連外取得市價。

本輪交付只有提案與官方資料，以上測試未執行。Claude 回報實作與驗收後，再由使用者決定網站整合。
