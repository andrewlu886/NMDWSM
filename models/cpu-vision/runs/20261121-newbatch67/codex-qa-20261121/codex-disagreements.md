# Codex 與 Claude 的分歧／待確認清單

以第 31 封的檔案為比較基準。以下包含訓練資格差異、讀字不確定和證據強度／規則一致性差異，不能把全部當成 Claude 判錯型號。所有變更都是建議，尚未改動 Claude 結果或訓練清單。

圖片根目錄：`C:\Users\leo20\Desktop\cpu訓練`。每張完整絕對路徑、SHA-256、原始盲讀、Claude 原文與處置均在相鄰的 `codex-disagreements.tsv/json`；本表路徑相對於該根目錄。

| 編號／圖片 | 原標籤 | Claude 判斷 | Codex 判斷／理由 | 處置建議 |
| --- | --- | --- | --- | --- |
| m007<br>i3-14100/散片/i3-14100_散片_027.jpg | i3-14100 | mismatch / conflict-edited<br>i3-14100 with NO S-spec and NO FPO lines (blank between model and e4) | 可以讀到 i3-14100；缺 S-spec/FPO 只支持疑似修圖或來源不明，沒有直接證據可斷言數位修圖。 | 維持暫不訓練，待來源／原檔核實 |
| m009<br>i7-14700KF/散片/i7-14700KF_散片_005.jpg | i7-14700KF | mismatch / conflict-sspec<br>i7-14700KF SRN3Y L404E675 | 完整 i7-14700KF 與 SRN3Y 相符，不能因另一張 14700 圖用了相同碼就兩張一起判衝突。官方碼只確認產品型號，不證明照片真偽。 | 建議解除 S-spec 衝突標記；先交 Claude 對齊，暫未納入訓練 |
| m011<br>i5-13500/散片/i5-13500_散片_006.jpg | i5-13500 | mismatch / conflict-edited<br>IHS shows INTEL CORE + SRL4T V135I018 but NO model line (model line blank) | 型號行空白，但 SRL4T 可讀，Intel 官方對應 i5-12600K，與 i5-13500 標籤不同。空白本身不證明修圖，不能直接投入。 | 維持隔離，補上 S-spec 所指型號，避免只寫 unknown |
| m020<br>R7-5800XT/盒裝/R7-5800XT_盒裝_005.jpg | R7-5800XT | mismatch / conflict-multi<br>two boxes: CPU windows read 'AMD Ryzen 7 5800XT' and 'AMD Ryzen 7 3800XT' | 左側 5800XT 可讀；右側可辨 3800X…，本次不足以確定是否帶 T。首次盲讀 3800X，不能獨立確認 Claude 的 3800XT。多型號隔離結論一致。 | 維持隔離；右側後綴留待確認 |
| m026<br>i9-14900KF/散片/i9-14900KF_散片_001.jpg | i9-14900KF | mismatch / conflict-edited<br>i9-14900KF with NO S-spec / FPO lines | i9-14900KF 可讀，S-spec/FPO 缺字；無法單憑空白證實數位修圖。 | 維持暫不訓練，待來源／原檔核實 |
| m027<br>i7-13700F/散片/i7-13700F_散片_002.jpg | i7-13700F | mismatch / conflict-edited<br>i7-13700F SRMBB with FPO/batch line blank | i7-13700F 與 SRMBB 官方對應一致；FPO 未顯示是完整性疑慮，不是型號衝突或修圖的確證。 | 維持暫不訓練，待來源／原檔核實 |
| m028<br>i5-13400F/散片/i5-13400F_散片_002.jpg | i5-13400F | mismatch / conflict-multi<br>i5-13400F SRMBN X243J942 | 主體 i5-13400F、SRMBN 可讀；背景 Intel 與 AMD CPU 失焦，不能聲稱逐顆完整 SKU 都已辨識。依多 CPU／浮水印規則仍不訓練。 | 維持隔離，記錄主體可讀／背景多 CPU 及浮水印 |
| m029<br>R7-5700X/散片/R7-5700X_散片_007.jpg | R7-5700X | mismatch / conflict-edited<br>IHS 'AMD Ryzen 7' with model number missing | 只有 AMD Ryzen 7，讀不到數字型號；無法證明一定修圖，應以完整型號讀不出記錄。 | 建議改列讀不出並維持不訓練 |
| m035<br>i5-14400/散片/i5-14400_散片_006.jpg | i5-14400 | mismatch / conflict-edited<br>i5-14400 but NO S-spec / FPO lines | i5-14400 可讀，S-spec/FPO 未顯示；空白不是已修圖的充分證據。 | 維持暫不訓練，待來源／原檔核實 |
| m036<br>i5-12400/散片/i5-12400_散片_010.jpg | i5-12400 | mismatch / conflict-edited<br>i5-12400 with NO S-spec / FPO lines | i5-12400 可讀，S-spec/FPO 未顯示；空白不是已修圖的充分證據。 | 維持暫不訓練，待來源／原檔核實 |
| c001<br>R7-5800X3D/散片/R7-5800X3D_散片_004.jpg | R7-5800X3D | confirmed / <br>AMD Ryzen 7 5800X3D, 100-000000651 | 5800X3D 及 OPN 可讀，序號／矩陣有馬賽克。若採所有數位修改一律排除，不能仍列可訓練；建議將序號遮蔽與型號篡改分開。 | 型號判斷一致；非型號遮碼是否允許，待使用者決定 |
| c060<br>R9-7900/散片/R9-7900_散片_005.jpg | R9-7900 | confirmed / <br>AMD Ryzen 9 7900, 100-000000590 | 原圖清楚是 100-000000514，不是 Claude 記的 100-000000590；圖上印 7900，AMD 官方 514 是 7950X、590 才是 7900。建議隔離，不能用印字或 OPN 任一側直接改標。 | 建議由確認／可訓練改為身分衝突隔離；不得逕改標 7950X |
| c093<br>R3-3200G/散片/R3-3200G_散片_004.jpg | R3-3200G | confirmed / <br>AMD Ryzen 3 3200G | 首次盲讀為 3100；解盲後重看 3200G 也可能。原檔僅 300×400，型號區約 100px 寬，本次不把受提示後的可能讀法當獨立確認，也不宣稱確定標錯。保留原始盲讀和裁切。該類其餘 4 張擴查均讀為 3200G。 | 建議暫不訓練，請 Claude 單張原圖／來源確認 |
| c100<br>R5-9600X/盒裝/R5-9600X_盒裝_009.jpg | R5-9600X | confirmed / <br>box label 'AMD Ryzen 5 9600X with Radeon Graphics' (partially masked) | 盒貼 9600X 清楚，其他識別欄被覆蓋；與 c001 同屬遮蔽非型號資料的規則一致性問題，沒有證據顯示型號被改。 | 型號判斷一致；非型號遮碼是否允許，待使用者決定 |

## 共同結論及補強證據

- 39 張原 mismatch：38 張維持隔離／暫不訓練，1 張（m009）建議解除 S-spec 衝突，需雙方對齊；未自動恢復。不同型號的 13 張直接讀字與 Claude 一致。
- m002（14100/SRMX2）、m005（14700/SRN3Y）、m013（285/SRQD5）都是圖片內部型號與官方碼衝突，維持隔離；不可擇一改標投入。
- m030 的 SRL4P 是 12700KF；m032/m034/m038 的 SRL4H 是 12900K。這些圖的印字與官方碼矛盾，隔離結論一致；實體是否同一顆及如何改字，不由批號單獨推斷。
- FPO 是批號，ATPO 才是序號。將相同 FPO 當同一顆 CPU 的確證需要修正；保守地把可疑相關照片留在同一群組可作防洩漏措施，但要註明是保守分組。
- c093 首次讀為 3100，揭盲後重看 3200G 也可能；這不是確定標錯。保留初讀及後續不確定狀態，請 Claude 對原圖／來源再確認。
- 依第 28 封擴查 R9-7900、R3-3200G 的所有其餘 confirmed 圖，共 8 張，與 Claude 型號判斷一致。OPN 很小的 e002 僅根據完整型號字，未聲稱讀到 OPN。
- 遮蔽序號／商業資訊（c001/c100）與型號行被改或內部身分矛盾不是同一證據。建議允許前者須滿足完整型號未遮、無內部衝突、來源可追溯，並排除在 OCR 序號任務外；若使用者選擇所有修改一律不收，兩張也應排除。

官方對照請見 [official-spec-evidence.md](official-spec-evidence.md)。本次未重新跑模型，模型預測欄保留為未重跑，避免把人工判讀當成模型輸出。
