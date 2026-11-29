# CPU 看不清時的網站回覆提案

本次只提案，不改網站。現有檔案為 `src/services/cpu-vision.js`，並非同名資料夾。行號以本次讀取版本為準。

## 回覆政策

只有直接可讀、經兩引擎核對的層級才可陳述。完整 SKU 未通過時，`model:null`，不把 Gemma 候選、外觀 Top-1 或歷史對話中的型號帶進查價／估價／瓦數工具。品牌／系列也不能由完整型號猜測反推；例如只讀到 Ryzen 7，不能自行加上 5000 系列。

| 可確定的內容 | 網站回答範例 |
|---|---|
| 讀到 Ryzen 7、5000 SERIES，但完整 SKU 不清楚 | 目前只能確定是 Ryzen 7 5000 系列，請拍晶片表面或盒子側邊的型號貼紙，讓完整型號與尾碼清楚入鏡。 |
| 只讀到 Ryzen 7 | 目前只能確定是 Ryzen 7，還讀不到完整型號。請補拍 CPU 表面或盒側型號貼紙。 |
| 只確定 AMD／Intel 品牌 | 目前只能確定是 AMD／Intel CPU。請靠近拍攝晶片表面或盒側型號貼紙，避免反光。 |
| 只看出 CPU，無可靠品牌／系列文字 | 目前看得出是 CPU，但讀不到型號。請補拍晶片表面的刻字，或盒子側邊的型號貼紙。 |
| 尾碼被遮住、反光或太小 | 完整型號尾碼目前看不清，請把最後的字母一起拍清楚；不要只拍盒子正面。 |
| 型號與識別碼、或盒子與 CPU 文字矛盾 | 照片中的識別資訊不一致，目前無法確認型號。請把 CPU 表面刻字與盒側貼紙分開近拍。 |
| 辨識服務逾時／無法使用 | 本次文字核對未完成，還不能確認完整型號。請重試，或直接輸入完整型號。 |
| 完整文字雙方一致，但當前模型不支援 | 照片上的型號文字可讀，但目前辨識流程尚未支援此型號。可直接輸入完整型號繼續；這不表示照片需要一直重拍。 |

此處的「或直接輸入完整型號」是使用者另行提供資訊，應記為 `confirmationSource:user_text`，不偽裝成影像驗證。僅回「對／好」不能確認一個從未展示過且未驗證的完整 SKU。

## 需要修改的位置（交 Claude 評估，尚未修改）

| 檔案與位置 | 現況與建議 |
|---|---|
| `public/AiService.js:259` analyzeHardwareImage | 新 policy、抄字 prompt、官方表與 adapter hash 納入 cache／diagnostics，避免沿用舊 verified 快取。 |
| `public/AiService.js:305` analyzeHardwareImageUncached | CPU 走獨立 Gemma transcription 與 EasyOCR，再做確定性核對；receipt 與其他硬體仍用各自流程。CPU 偵測不能只依 Gemma 新 JSON 是否含 `Category: CPU`，需有明確 CPU 路由／兼容包裝。 |
| `public/AiService.js:339`、`:353` | 新結果經 adapter 建立識別記錄；停止將 Gemma SKU 候選餵給用作獨立證據的 OCR。Gemma 抄字 JSON 不偽造為 `Model:` 候選。 |
| `public/AiService.js:897`、`:898`、`:905` | recognitionOnly 與一般圖片提問共用相同回覆政策；不完整即回補拍文字，回覆 JSON 的 model 仍為 null。 |
| `public/AiService.js:903`、`:921` | 查價工具只吃本次圖片通過完整核對的 SKU；unknown、conflict、partial、unsupported 或 degraded 不從 imageAnalysis／舊對話取完整候選。 |
| `src/services/cpu-vision.js:26`、`:79` | 本地 worker 與 shared gateway 需傳遞、驗證雙方獨立證據；可新增 adapter，保留禁止呼叫端任意檔案路徑與現有大小限制。 |
| `src/services/cpu-vision.js:109` cpuModel | 補完整 X3D2／Dual Edition 等官方對照，保留所有尾碼；不對未知變體做相似匹配。兩個 checkpoint 的支援類別要分別看各自 metadata。 |
| `src/services/cpu-vision.js:133` cpuEvidence、`:195` mergeCpuAnalysis | 改由可追溯的逐字一致證據作門檻；未核對的完整候選只留在診斷，不再生成「初步候選是某完整型號」的使用者文字。 |
| `src/services/cpu-vision.js:216` collaborateCpuAnalysis | Llama／Gemma 重問不得取代獨立讀字；部分資訊和重拍原因由規則保留。 |
| `src/services/cpu-vision.js:296` buildCpuRecognition | 新增 recognitionLevel／partialIdentity／retake 欄位，完整核對未過時 model=null、requiresConfirmation=true；不得以 partial 進行自動採用。 |
| `src/services/cpu-vision.js:325` cpuRecognitionReply | 目前 candidate 分支會直接輸出完整候選名；改為依已核實品牌／系列與原因回覆補拍引導。 |
| `src/services/cpu-vision.js:343` normalizeCpuRecognition | 舊 policy 的 verified 標記不自動升級為新雙引擎驗證，shared gateway 缺新證據時退回 partial/unreadable。 |
| `src/services/cpu-vision.js:362` cpuConfirmationReply | 備援路徑同樣禁止完整候選猜測，避免只改主要回覆後從 fallback 洩漏候選。 |

關聯修改點：`src/services/image-diagnostics.js:5` 版本、`:7` prompt、`:10` cpuVersion；`public/hardware-context.js` 對影像記錄的正規化／工具上下文；`public/chat-widget.js:2159`、`:2174`、`:2210` 的影像記錄與自動採用分支。這些都只列提案，不直接改。現有 `test/cpu-recognition-contract.test.js`、`cpu-image-ui.test.js`、`cpu-vision.test.js` 有完整候選展示的舊行為斷言，Claude 需先列出政策變更再更新測試，不能為通過舊測試保留猜測。

## 建議資料契約

```json
{
  "schemaVersion": 2,
  "policyVersion": "cpu-crossread-v1",
  "status": "unreadable",
  "model": null,
  "candidates": [],
  "requiresConfirmation": true,
  "recognitionLevel": "series",
  "partialIdentity": {"brand": "AMD", "family": "Ryzen 7", "series": "5000", "source": "uploaded_image_dual_transcription"},
  "retake": {"required": true, "reason": "model_text_unreadable", "target": "cpu_surface_or_box_side_label"}
}
```

為相容舊 UI，先保留現有 status 集合，新增 recognitionLevel 區分 brand/family/series/exact/none。新版 schema 若需同時支援 gateway，先明確版本協議再接網站。原始候選可放本地診斷報告，但不成為 user-visible candidates，也不進工具上下文。

系列回覆的 partialIdentity 應由兩方一致讀到的「AMD／Intel」「Ryzen 7」「5000 Series」等 token 獨立產生；不能從候選完整型號去掉尾碼來假裝成已讀到系列。若只有某區的系列可讀，但其他區有型號矛盾，仍以 conflict 回覆。

## 交付與驗收

Claude 先提供離線 adapter、案例結果與政策差異清單供使用者確認；本輪不接網站。之後若核准接網站，要以實際 valuation.html 圖片上傳流程驗收，不只測 helper 或另寫 API。測試中阻斷外部價格／估價工具，確認 partial/conflict/timeout 都不會帶 SKU 呼叫工具，原型不碰既有 DB。
