# 第一期 CPU 交叉讀字原型審查

2026-11-22；回覆 AI Bridge main 第 53 封。審查結論：**目前不建議進第二期接網站，應先修正離線規則及回覆錯誤，再交使用者決定。** 這不是要求替換模型或開始修程式；本次只審查。

核對 Claude 指定的報告、三份結果與四支程式；只用既有快取重放，沒有重新呼叫 Gemma／EasyOCR、沒有訓練。六種模式 × 351 張，共 2106 次決策，與發表數字完全一致；145 筆重拍內容也逐筆重現。另看 **10/26 張救援原圖、11/145 張重拍原圖**，使用目的抽樣，涵蓋薄弱 OCR、只讀識別碼、尾碼、新型號、系列錯誤、正確拒答與誤否決；不是隨機準確率估計。

證據：`replay-verification.json`、`replayed-summary.json`、`decision-traces.json`、`visual-spot-checks.json`、`synthetic-decision-counterexamples.json`、`schema-counterexamples.json`。合成反例是程式規則測試，**不代表在既有 351 張中發現完整 SKU 誤採用**。

## 1. Gemma 救援／否決是否有漏洞

有。完整 SKU 的本批計分確實為 0 錯，但以下輸入可讓目前程式違反應拒答的條件，不能直接接網站。

### F1／P1：救援繞過衝突與停用開關

位置：[crossread_prototype.py:152](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/crossread_prototype.py:152)，以及 [text_v3.py:55](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/text_v3.py:55)。

`sku in e_raw or sku in e_raw_codes` 只檢查任一低分讀字是否支持 Gemma，沒有確保其餘型號／碼不矛盾。`raw` 門檻為 0，品牌／系列 head 一致也能令 visual_ok 通過；26 個救援中只有 2 個與影像 Top-1 相同，因此不能把 visual_ok 解讀為影像模型確認了同一完整型號。

直接執行原程式的決策分支，可重現：

| EasyOCR 輸入 | Gemma | 實際結果 | 應有結果 |
|---|---|---|---|
| i5-12400=.99；i5-12400F=.01 | i5-12400F clear | gemma_rescue → 12400F | 有不同完整型號，拒答；不能只挑有利讀字 |
| SRL4X=.99；i5-12400F=.01 | i5-12400F clear | gemma_rescue → 12400F | 清楚官方碼指向 12490F，應拒答／不支援 |
| i5-12400F=.01；policy.enabled=false | i5-12400F clear | gemma_rescue → 12400F | 停用 policy 時不得採用 |

第二例尤其危險：`text_v3` 先因 raw 印字與高分印字不同給出 low_confidence_suffix，還沒走到 sku_not_supported；救援遂掩蓋了 .99 的範圍外官方碼。strict 分支也能覆蓋基礎拒答，例如 SRL5Y=.99、i5-12400F=.01、Gemma=SRL5Y 時變成 both_engines→12400。

修正建議：將「所有已知完整型號／官方碼的衝突、未解決尾碼、支援範圍與 policy.enabled」設為三種模式共用的前置門檻，救援與 strict 均不能繞過。低分救援需保留來源區域與原始文字，定義最低證據品質及歧義處理；不能只用任意分數的集合 membership。未來門檻只能在 validation 上選，保留拒答原因。

### F2／P1：類別外的完整型號不會觸發否決

位置：[crossread_prototype.py:32](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/crossread_prototype.py:32)、`:150`。

印字解析使用 `text_matches(..., labels, ...)`，只看當前模型類別。EasyOCR=.99 的 i5-12400F，而 Gemma 清楚抄 i5-12490F，後者不在 labels，g_all 變空，仍採用 12400F。官方碼已支援範圍外型號，但純印字仍有缺口。

修正建議：先解析所有完整 SKU 的語法與官方對照，不受模型類別白名單限制；先檢查矛盾，最後才判斷可不可以由當前模型支援。未知完整尾碼也不可縮成已知基礎款。

### F3／P1：帶 ? 的不完整字仍可被當成完整 SKU

位置：[crossread_prototype.py:143](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/crossread_prototype.py:143)，呼叫 [common.py:51](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/common.py:51) 的共用 matcher。

EasyOCR 低分 i5-12400、Gemma `i5-12400?` 且 legibility=clear，實際救援為 i5-12400。原因是 matcher 將 ? 當作型號結束，沒有保留尾碼不確定狀態。prompt 明確要求讀不清用 ?，這正是模型可能產生的正常失敗表示，不能把 clear 自評換成 .95 後直接接受。

修正建議：新 adapter 在匹配前保留並拒絕目標 token 中的不確定字符／未解決尾端；不要修改本次禁止修改的 common.py。請以新模組或 wrapper 處理。

### F4／P2：schema 未真正驗證，失敗可能進快取或中斷整批

位置：[gemma_transcribe.py:45](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/gemma_transcribe.py:45)；[crossread_prototype.py:28](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/crossread_prototype.py:28)。

本地驗證只檢查 lines 是 list、text 是字串。以 mock HTTP 執行真正的 transcribe，可讓「缺 legibility、非法 enum、超過 64 行、text 超過 160 字、done_reason=length」全部回 status=ok；缺 legibility 接著令 gemma_lines 發生 KeyError。這些測試沒有真的發送 HTTP。

修正建議：完整驗證欄位、型別、enum、數量／長度與截斷狀態，再進快取；consumer 也要安全處理無效資料。只需現有 Python 判斷，不需要安裝驗證套件。Gemma 自評 clear 應是狀態，不能宣稱 .95 為已校準的正確率。

目前實際快取只有一筆失敗，記為 `failed: HTTPError`（R9-7950X_盒裝_002），不能據此寫成「一次 schema 不符」。因未保存 HTTP 狀態／原始回覆，無法進一步分類；請修正報告文字及診斷欄位。

## 2. 驗證集選擇與測試集使用

**就可見程式而言，未發現用 test 真值調整決策或在 test 上選閾值。** 真值 `r['label']` 只在決策後用來計分；Gemma 的輸入是固定 system/user prompt 加匿名 JPEG，不含檔名、真值、候選、OCR 或碼表。EasyOCR 的 second pass 與 Gemma 分開產生，這部分符合獨立讀字方向。

validation 的三模式比較可重現：v4+v3 97/193、v4+v3+Gemma 112/193、strict 47/193。在本批採用無錯的前提下選 112/193，有數字支持。live 的相應值是 96、110、47。固定 test 的 78/138 沒有進入程式的選擇條件。

但**不能獨立證明人工過程從未看 test 來調設定**：原型一次產生所有資料集、模式、checkpoint 的分數，沒有 validation-only 的選擇檔、先於 test 的鎖定時間、完整輸入 hash 或設定清單。三種模式只有固定 .6 的門檻；未見第 52 封提到的 .6／.85 validation 比較，不能聲稱門檻本身也是這次 validation 選出的。

建議新增可追溯的 validation-selection 記錄（模式、checkpoint、閾值、救援／否決策略、policy/map/code/prompt/preprocessing hash、模型 digest），先落盤再出 test 報告。快取 key 目前只有圖片 SHA+PROMPT_HASH，後者含模型名稱但不含 digest、seed、num_predict、影像預處理；這些變更應使快取失效。

第 49／53 封已承認 fixed test 多次用於開發、holdout2 曾以網站答對篩選。這次依審查發現修 bug 是必要的，但之後既有 test 只能當回歸集，不能重新包裝成未見資料的泛化成績。新獨立測試組是否補收，由使用者決定。

## 3. 重拍文字與 partialIdentity

「拍晶片表面或盒側型號貼紙」「衝突時分開拍」的方向恰當，也沒有把未採用的完整候選直接講成確定 SKU。但 **partialIdentity 目前會產生錯誤資訊，必須修正（F5／P1）**。

位置：[crossread_prototype.py:52](C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision/crossread_prototype.py:52)，尤其 `RYZEN.*?\b([3579])\b`；回覆在 `:74`。

它把所有區域、EasyOCR 與 Gemma 混為一串，取第一個匹配，不檢查兩方品牌／系列矛盾。GHz 數字、孤立字元或幻覺型號可以被拼成新的系列身分。

已看原圖確認的案例：

| 原圖（檔名） | 圖上支持的系列 | 原型 partialIdentity／回覆 | 審查 |
|---|---|---|---|
| R5-5500X3D_盒裝_003.jpg | Ryzen 5；盒貼完整寫 5500X3D | 回覆 Ryzen 3 | 錯，取到了 3.0 GHz 的 3 |
| R5-9600X_盒裝_006.jpg | Ryzen 5、9000 SERIES | 回覆 Ryzen 9 9000 系列 | 錯，Gemma 的 5900X 幻覺與別行系列混合 |
| R9-9950X3D_盒裝_002.jpg | Ryzen 9、9000 SERIES | 回覆 Ryzen 5 9000 系列 | 錯，孤立 OCR 5 覆蓋了另一方 Ryzen 9 |
| R3-3200G_盒裝_001.jpg | Ryzen 3；盒上確實印 2ND GEN | 回覆 Ryzen 7 2 代 | 系列錯；這次不把盒上原文 2 代本身判錯 |
| R7-5700X_散片_001.jpg | Ryzen 7 | metadata 記 Ryzen 3，畫面只回尾碼不清 | 結構化欄位錯，尚未顯示出來也不可交下游 |
| R9-5900X_盒裝_003.jpg | Ryzen 9 | metadata 記 Ryzen 3，畫面只回尾碼不清 | 結構化欄位錯；3.7 GHz 不是 Ryzen 3 |

因此「0 錯」只涵蓋完整 SKU 採用，不涵蓋品牌／系列回覆。這次已確認 **4 筆使用者可見的錯誤系列回覆，另 2 筆錯誤 metadata**。此為目的抽樣找出的實例，不把 6/11 當母體錯誤率。

修正建議：逐來源、逐區域保存 token；系列只從相鄰、完整的品牌／系列標記取值，刪除跨任意文字取單字數字的 fallback。若兩方不同或無法綁定，退回雙方無矛盾支持的較粗層級，最保守只說 CPU。世代須綁定處理器語境，不能把 PCIe Gen、3D V-Cache 世代或獨立數字當 CPU 世代；只讀到 13TH GEN 而沒有品牌錨點時不單獨說「只能確定是 13 代」。Gemma 自評 clear 並不保證抄字正確。

此外 `visual_disagrees` 的 i7-13700KF_盒裝_003：原圖、兩方文字均讀得到完整型號，但回「還讀不到完整型號」，原因描述不準。可改成「本次型號核對尚未通過」；`low_confidence_suffix` 也不一定真的是最後字母模糊，不能一概說尾碼讀不清。不要為改善文字而放寬採用規則。

## 4. 原圖抽查結果

全部 26 個救援在快取重放中都與既有真值相符；其中下列 **10 張原圖也已獨立確認型號正確**：

| 集合 | 圖片 | 可讀證據 |
|---|---|---|
| validation | i3-13100_散片_053.jpg | i3-13100／SRMBU |
| validation | i3-13100F_盒裝_004.jpg | 盒正面 i3-13100F |
| validation | R5-3400G_散片_007.jpg | Ryzen 5 3400G／YD3400C5M4MFH |
| validation | Ultra 5 225F_散片_005.jpg | Ultra 5／225F／SRQD2 |
| validation | R9-7900X_盒裝_003.jpg | 盒窗 Ryzen 9 7900X；raw OCR 同時有 7900、7900X，顯示規則歧義仍需處理 |
| fixed test | i9-12900_散片_007.jpg | i9-12900／SRL4K |
| fixed test | i5-14400F_散片_002.jpg | i5-14400F／SRN47 |
| fixed test | R5-5600XT_散片_002.jpg | Ryzen 5 5600XT，XT 完整 |
| fixed test | R7-7700X_盒裝_001.jpg | Ryzen 7 7700X／100-000000591 |
| newClassTest | web_20261116_a285alt_0.jpg | Ultra 9 285／SRQD4，沒有 K |

其餘 16 個救援沒有在本次逐張看原圖，不能宣稱全部獲獨立目視證實。完整絕對路徑、SHA、讀字和判斷保存在 visual-spot-checks.json。

11 張重拍抽查中：上述 6 筆 partialIdentity 有錯；R9-7950X_盒裝_008 是確實的誤否決（晶片寫 7950X，Gemma 抄成 7600X）；i7-14700_散片_004 的印字 i7-14700 與 SRN3Z→14700F 相衝突，拒答正確；i7-13700KF 的拒答符合既有視覺門檻但說明不準；Ryzen 5 3600 盒照的 Ryzen 5／3RD GEN 與 i3-13100F 小盒照的 Core i3 部分描述恰當。

## 5. 是否可進第二期，以及需要先完成什麼

**目前不建議。** 至少先完成以下修正／證據，再讓使用者選擇是否接網站：

1. 統一不可繞過的衝突、不完整 token、unsupported、disabled-policy 門檻，補 F1–F3 的反例測試，涵蓋 rescue 與 strict。
2. 修 partialIdentity 的跨行／跨來源拼接與系列衝突；重新檢查全部 145 筆回覆及結構化身分欄位，增加部分資訊的錯誤指標。
3. 真正驗證 schema、錯誤／截斷處理，避免無效資料被當 ok 或令流程崩潰；修正 HTTPError 與 schema 錯誤的分類。
4. 另存修正版 run，不覆蓋本次結果；保留既有分母，補 validation 選擇鎖定及完整輸入／設定 hash。不要藉修回覆而改測試真值或搬動 split。
5. 將預計上網的排程當成明確模式驗證：目前程式對 **全部 351 張**跑 Gemma，才有否決功能。若只在 v3 拒答時呼叫 Gemma，會變成「只救援」，原本已採用的圖無法被否決。就這批快取推算 validation 將是 113/193，而非報告的 112/193，這是另一個模式，不得直接套用本報告宣稱已驗收。
6. 正式整合前量冷啟動、錯誤／逾時的端到端延遲，並將 prototype 的 120 秒 timeout 改為與網站階段預算協調且可取消；目前暖機單次 Gemma 的 p50/p95 不代表整個網站流程。第二期還須實際 valuation.html 上傳、記憶體 DB、payload 不帶檔名／型號提示、partial 不進工具等驗收；本次沒有接網站或執行這些測試。

使用者需要決定的事項（建議先完成上述修正再決定上網）：

- 是否先請 Claude 修正第一期離線原型並再審，第二期維持暫停。
- 修正後選「原模型＋新讀字」或「v4＋新讀字」。先前不採用 v4 的決定不能被這次原型的預設覆蓋；第 51 封另指出 v4 含 1 張事後發現識別碼矛盾的訓練圖，未重訓，這項限制要一併知悉。
- Gemma 要對所有圖片做否決＋救援，還是只對拒答圖做救援以節省等待；以及 Gemma 失敗時允許退回已核准的 v3，還是一律請使用者重試。這是產品採用策略，須先在 validation 分開報告，不由接線時順便更換。
- 接網站前是否補收未經網站答對篩選、不同實體的新盲測照片，來評估真正新增資料的表現。

本次沒有修改 Claude 檔案、網站、現行模型或圖片，沒有訓練、安裝、commit/push。受保護檔案雜湊核對見 integrity-verification.json；所有審查產物僅在本 reports 目錄。
