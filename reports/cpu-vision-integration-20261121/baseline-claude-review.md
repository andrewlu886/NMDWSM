# 新增67張：舊模型與Claude逐張對照

這是訓練前對照。舊模型不涵蓋這10個新增型號，因此Top-1只是其既有類別的候選，不是新增型號的辨識依據。新模型尚未訓練，無新舊準確率改善宣稱。

Claude已逐張看圖；目前可用 56 張，待確認或隔離 11 張。完整67張路徑、標籤、模型候選、Claude判斷、理由、來源及雜湊見 baseline-claude-review.json。

## 本輪暫不使用的圖片

| 圖片 | 原標籤 | 舊模型候選 | Claude判斷 | 理由 |
|---|---|---|---|---|
| [eb265f_2](C:/Users/leo20/Desktop/cpu訓練/Ultra 7 265F/盒裝/web_20261116_eb265f_2.webp) | Ultra 7 265F | i9-14900K使用者授權：Ultra 9 285 使用者補圖正式入庫（只補圖，不訓練）。

依據：
- 審查：reports/cpu-user-ultra9-285-review-20261124/claude-review.json（#1、#2、#3 全部 pass；你在 #111 同意）
- 裁切：reports/cpu-user-ultra9-285-review-20261124/claude-crop-03.json（id useru9285-03-cpu-crop，SHA d845de80e73707de50bf2a8ca00081453a1fd43258212d30e37444b0bd353983）
- 基底 plan：models/cpu-vision/runs/20261123-14600-topup/split-plan.json（1527 rows）

要做的事：
1. 從 C:\Users\leo20\Desktop\cpu訓練\_待審_FB\Ultra 9 285\散片\ 複製以下 4 個檔案到 C:\Users\leo20\Desktop\cpu訓練\Ultra 9 285\散片\：
   - user_20261124_u9285_01_5bee7dc99f.webp  → entityGroup useru9285:X513N699
   - user_20261124_u9285_02_1e2d2091dd.jpg   → entityGroup useru9285:L503F191
   - user_20261124_u9285_03_ee89907db6.jpg   → entityGroup useru9285:L448G648
   - user_20261124_u9285_03_ee89907db6_cpu-crop.png → 同 L448G648 組；pass-derivative；countsAsIndependentCpu=false；derivedFrom 和 mustShareSplitWith 都填 #3 原圖
   - 檔名沿用 i5-14600 那批的規則（Ultra 9 285_散片_001 起，副檔名不變）。目標資料夾目前只有 web_20261116_* 三個檔案，沒有編號檔。複製前先確認不會撞名；複製後確認 SHA 和來源相同。
2. 建立新的 run：models/cpu-vision/runs/20261124-u9285-topup/
   - split-plan.json：前 1527 rows 必須和基底一模一樣（當作前綴），後面接 4 筆新的 row，split 全部填 train，總數 1531。
   - independentUnitVerified=false，trainingExecuted=false。
3. 不能改動：舊的正式圖、既有的 runs、model.pt、網站、_待審_FB 裡的原始檔案。不刪除任何檔案，不安裝套件，不訓練，不 commit。
4. 做完後回報：4 個檔案的新路徑和 SHA、新 plan 的路徑、總 row 數、Ultra 9 285 散片可用組數（預期是 4）。Claude 會再獨立驗證一次。F | Ultra 7 265F (inferred from related image; not directly verified) | 本圖看不到型號，只能靠同相簿/同一實體推定 |
| [13600a_gallery_1_hq](C:/Users/leo20/Desktop/cpu訓練/i5-13600/散片/web_20261116_13600a_gallery_1_hq.jpg) | i5-13600 | i5-12600K | i5-13600 (inferred from related image; not directly verified) | 本圖看不到型號，只能靠同相簿/同一實體推定 |
| [14900fbox_album_1](C:/Users/leo20/Desktop/cpu訓練/i9-14900F/盒裝/web_20261116_14900fbox_album_1.jpg) | i9-14900F | i9-12900 | unknown | 盒面型號小字模糊；只靠 Discrete Graphics Required 與同盒推定，不算直接可讀 |
| [14900fbox_album_5](C:/Users/leo20/Desktop/cpu訓練/i9-14900F/盒裝/web_20261116_14900fbox_album_5.jpg) | i9-14900F | i9-12900 | i9-14900F (inferred from related image; not directly verified) | 本圖看不到型號，只能靠同相簿/同一實體推定 |
| [gdm285_2](C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/盒裝/web_20261116_gdm285_2.jpg) | Ultra 9 285 | i7-12700K | unknown | 透窗小字模糊，型號與 S-spec 不能直接可靠讀出 |
| [ascii285_0](C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/盒裝/web_20261116_ascii285_0.jpg) | Ultra 9 285 | i7-14700KF | unknown | 本圖無法分辨型號尾碼 |
| [ts9950_6](C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_6.jpg) | R9-9950X3D2 | R9-7900X3D | R9-7950X3D | 目視讀到的型號與標籤不同 |
| [ts9950_7](C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_7.jpg) | R9-9950X3D2 | i7-12700K | R9-9950X3D | 目視讀到的型號與標籤不同 |
| [a285alt_2](C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/散片/web_20261116_a285alt_2.jpg) | Ultra 9 285 | i7-13700KF | Ultra 9 285 (inferred from related image; not directly verified) | 本圖型號行不可讀，靠缺角與批號片段比對為同一顆 |
| [cpu_images_i512600_box_1](C:/Users/leo20/Desktop/cpu訓練/i5-12600/盒裝/web_20261116_cpu_images_i512600_box_1.jpg) | i5-12600 | i7-12700 | i5-12600 (readable; watermark exclusion) | 型號可讀，但有網站浮水印，違反收集規則 |
| [cpu_images_i512600_box_4](C:/Users/leo20/Desktop/cpu訓練/i5-12600/盒裝/web_20261116_cpu_images_i512600_box_4.jpg) | i5-12600 | i7-12700KF | unknown: SKU/S-spec conflict | 型號字樣 i5-12600 與 S-spec SRL4T 矛盾；Intel 原廠 SRL4T = i5-12600K、SRL5T = i5-12600；隔離不改標 |

以上圖片均不進訓練，未移動、刪除或直接改標原圖。

## 資料分割約束

- 相同實體、同相簿以及跨網站相同拍攝必須整組分配。
- 舊test/validation不回流train；新舊共同測試只能使用雙方訓練時未見的圖片群。
- i5-14600只有1個獨立實體，不可製造獨立測試分數；Ultra 5 245只有2組，不足以三份獨立切割。
- 舊catalog未確認資料必須保留狀態，不可直接重訓為已確認標籤。

## 進度

A備份及依賴檢查、B逐張新圖複核已完成。C分組實作、D重訓與同集比較、E新模型錯誤/低信心逐張複核尚未完成；Claude目前等待使用者在其會話中的續行回覆。
