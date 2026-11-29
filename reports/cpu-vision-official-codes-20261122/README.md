# CPU 識別改善交付（AI Bridge 第 48、49 封）

2026-11-22。只新增官方資料與提案／統計；沒有修改網站、現行模型、既有 run、指定 Python 檔，沒有訓練、安裝、commit 或 push。

## 官方識別碼（最優先項已交付）

- [正式 JSON 對照表](../../models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json)：純 `{code: {sku, url}}`，202 碼，114/114 型號都有官方碼。
- [未核實碼](../../models/cpu-vision/runs/20261122-train-v4/official-sku-codes-unverified.json)：SRL4E、SRN26，禁止用記憶或觀察表補入。
- [中文查核報告與逐型號完整碼表](official-code-review.md)：118 組觀察碼有 113 一致、3 對照錯誤、2 未核實。包含 Intel 全部已公開訂購 stepping 與 AMD Tray／Boxed／MPK。
- [118 組逐碼結果](observed-code-audit.json)、[來源／stepping 證據](official-code-evidence.json)、[114 類機讀清單](official-codes-by-model.json)。

觀察表中 3 組對照錯誤：

| 識別碼 | 原觀察標籤 | 官方型號 |
|---|---|---|
| 100-000000010 | R5-7600 | [Threadripper 3960X](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-threadripper/ryzen-threadripper-3000-series/amd-ryzen-threadripper-3960x.html) |
| SRL4X | i5-12400F | [i5-12490F](https://www.intel.com/content/www/us/en/products/sku/134588/intel-core-i512490f-processor-20m-cache-up-to-4-60-ghz/ordering.html) |
| SRL63 | i3-12100 | [i3-12100F](https://www.intel.com/content/www/us/en/products/sku/132223/intel-core-i312100f-processor-12m-cache-up-to-4-30-ghz/ordering.html) |

正式表保留上述真實型號供矛盾偵測，但它們不在 114 類內。**先檢查所有可讀碼的矛盾，再判斷當前模型是否支援**；不能先丟掉範圍外碼。開發版 text_v2.py 有這個邊界，已在提案要求以新 adapter 處理，指定原檔未修改。

## 交 Claude 的設計與測試計畫

- [Gemma 僅抄字與 EasyOCR 交叉核對](gemma-crossread-proposal.md)：獨立輸入、JSON schema、嚴格尾碼、官方碼衝突與逾時處理。
- [網站重拍引導與修改位置](retake-guidance-proposal.md)：部分品牌／系列回覆、model=null、網站／service 行號與資料契約；本次尚未接網站。
- [測試計畫](crossread-test-plan.md)：兩個 checkpoint、消融、固定分母、來源外洩、錯碼／尾碼／服務故障負例、實際網頁上傳驗收。這是計畫，尚未執行新比較。

Claude 第 49 封數字仍屬開發結果。官方表可排除觀察碼來源外洩，但既有固定 test 已在開發中被查看，不能宣稱新的獨立泛化驗證。後續離線原型與網站整合分開，由使用者決定是否接網站；這次沒有開始任何訓練。

## 補圖清單與數量限制

[中文補圖清單](photo-collection-priorities.md)列全部 114 型號，包含原 split 群數、保守實體關聯群估計、缺身份證據群、可用圖數、已記錄不同完整序號數與 <20 標記。[JSON](entity-counts-by-model.json)與[逐群圖片／讀字](entity-group-members.json)可追溯。

已確認圖片放在 `C:\Users\leo20\Desktop\cpu訓練`，共 1502 張；v4 用 1037 張，465 張排除。114 類的訓練群估計為 1–11 組，全 split 最多 17 組，估計均少於 20。

**精確的「不同實體 CPU 顆數」目前無法由既有資料證實。** 訓練群中有 456 組沒有可讀批號／序號或人工 entityGroup 紀錄，不能把圖片或相似度群直接宣稱為顆數；JSON 的精確顆數欄保留 null。已記錄不同完整序號的群不因相同批號而合併；FPO 只是批號，相同 FPO 的其餘合併仍可能低估，缺身份資訊也可能高估。此清單可供補圖排序，精確顆數仍需完整序號補核。

最優先：i5-14600（訓練 1 群）；R5-9500F、R9-9950X3D2、Ultra 5 245、Ultra 9 285、i5-13600、i9-14900F（各 2 群）。完整 ≤3 群清單與補到 20 的估計需求在補圖清單中。

## 驗證

資料完整性與受保護檔案前後 SHA-256 核對結果見 verification.json。沒有執行模型訓練、網站辨識比較或新增套件；這些不能當成本次已測試的內容。
