# 新增 67 張：Claude 目視標籤複核（B 階段）

複核日期：2026-11-21。每張圖都實際看過原圖，字小的地方另外放大確認。逐張的最終判定以 `manifest-new67.json` 為準。`visual-review-new67.tsv` 是看圖當下的原始筆記，其中的狀態可能已被後續重新判定取代。

圖片根目錄：`C:/Users/leo20/Desktop/cpu訓練/`。下表路徑都相對於這個目錄，點連結可直接開啟原圖。

| 判定 | 張數 | 說明 |
|---|---:|---|
| 可用 | 56 | 完整型號或官方識別碼可直接讀出 |
| 待使用者決定 | 5 | 本圖看不到型號，或有浮水印；預設不進訓練 |
| 隔離 | 6 | 標錯、矛盾或無法直接讀出；不進訓練 |

共 11 張不進訓練。

## 隔離（6 張）

| 圖片 | 標籤 | Claude 讀到 | 原因 |
|---|---|---|---|
| [R9-9950X3D2/盒裝/web_20261116_ts9950_6.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_6.jpg>) | R9-9950X3D2 | **AMD Ryzen 9 7950X3D**，OPN 100-000000908，©2022 | 標錯：其實是 7950X3D |
| [R9-9950X3D2/盒裝/web_20261116_ts9950_7.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_7.jpg>) | R9-9950X3D2 | **AMD Ryzen 9 9950X3D**（沒有「2」，也沒有 Dual Edition），OPN 100-000000719 | 標錯：其實是 9950X3D |
| [i5-12600/盒裝/web_20261116_cpu_images_i512600_box_4.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/i5-12600/盒裝/web_20261116_cpu_images_i512600_box_4.jpg>) | i5-12600 | 散熱蓋寫 i5-12600，但 S-spec 是 **SRL4T**，FPO V134J040 | 矛盾：依 Intel 原廠訂購頁，[SRL4T = i5-12600K](https://www.intel.com/content/www/us/en/products/sku/134589/intel-core-i512600k-processor-20m-cache-up-to-4-90-ghz/ordering.html)、[SRL5T = i5-12600](https://www.intel.com/content/www/us/en/products/sku/96149/intel-core-i512600-processor-18m-cache-up-to-4-80-ghz/ordering.html)。隔離，不改標 |
| [Ultra 9 285/盒裝/web_20261116_ascii285_0.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/盒裝/web_20261116_ascii285_0.jpg>) | Ultra 9 285 | 盒子斜放，看不到型號貼紙 | 無法從圖分辨 285 或 285K |
| [i9-14900F/盒裝/web_20261116_14900fbox_album_1.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/i9-14900F/盒裝/web_20261116_14900fbox_album_1.jpg>) | i9-14900F | 盒面型號小字模糊 | 只能靠「Discrete Graphics Required」和同一個盒子推定，不算直接可讀 |
| [Ultra 9 285/盒裝/web_20261116_gdm285_2.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/盒裝/web_20261116_gdm285_2.jpg>) | Ultra 9 285 | 透過盒窗拍到的小字模糊 | 型號與 S-spec 都讀不出可靠結果 |

## 待使用者決定（5 張，預設不使用）

| 圖片 | 標籤 | 狀況 |
|---|---|---|
| [Ultra 7 265F/盒裝/web_20261116_eb265f_2.webp](<file:///C:/Users/leo20/Desktop/cpu訓練/Ultra 7 265F/盒裝/web_20261116_eb265f_2.webp>) | Ultra 7 265F | 盒背，看不到型號；與 eb265f_0/1（標籤清楚）是同一個盒子 |
| [i9-14900F/盒裝/web_20261116_14900fbox_album_5.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/i9-14900F/盒裝/web_20261116_14900fbox_album_5.jpg>) | i9-14900F | 盒背或側面，只看得到 i9；與 album_6（標籤 SRN3W / Batch X343M205）是同一個盒子 |
| [i5-13600/散片/web_20261116_13600a_gallery_1_hq.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/i5-13600/散片/web_20261116_13600a_gallery_1_hq.jpg>) | i5-13600 | 低角度側拍，看不到字；背景與磨痕和 gallery_0（X327L018）相同 |
| [Ultra 9 285/散片/web_20261116_a285alt_2.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/Ultra 9 285/散片/web_20261116_a285alt_2.jpg>) | Ultra 9 285 | 斜拍，看得到「L45…」，缺角位置與 a285alt_0（L451G685）相同 |
| [i5-12600/盒裝/web_20261116_cpu_images_i512600_box_1.jpg](<file:///C:/Users/leo20/Desktop/cpu訓練/i5-12600/盒裝/web_20261116_cpu_images_i512600_box_1.jpg>) | i5-12600 | 型號可讀，但盒子中央有半透明網站浮水印 |

## 靠官方識別碼判定為可用

- `i9-14900/散片/web_20261116_14900spec_8.jpg`：型號行很淡，但 S-spec SRN3V 可讀。依 [Intel 原廠訂購頁](https://www.intel.com/content/www/us/en/products/sku/236793/intel-core-i9-processor-14900-36m-cache-up-to-5-80-ghz/ordering.html)，SRN3V = i9-14900。

## 已解決的疑點

- `x3d2_10`：散熱蓋清楚寫 AMD Ryzen 9 9950X3D2 Dual Edition，OPN 100-000001978，F444895W50106。網址寫 9950x3d 不影響判斷。
- `u285bare_4` 與舊圖 `Ultra 7 265KF_散片_002` 外觀相近：前者是 Ultra 9 285 SRQD4 L503F562，後者據 Codex 目視是 265KF SRQCU，批號不同。兩者只是構圖相似，不是同一顆。

## 同一實體群組（C 階段分割時同組只能放在一邊）

- i5-14600：3 張全是同一顆（X423P616），**只有 1 個獨立實體**，無法切出測試集。
- i9-14900F eBay UK：5 張是同一個盒子（X343M205），包含 `i9_14900f_0`。
- Ultra 7 265F eBay：4 張是同一個盒子（S/N U5BK34580154），包含 `ultra265f_2`。
- R9-9950X3D2 共 3 個獨立實體：TechSpot（W50111：ts9950_9/12/13、x3d2_2）、XFastest（W50087：xf9950_2/4/7）、HardwareZone（W50106：x3d2_10）。
- i5-12600 `box_3` 與 `box_8`：不同網站，但是同一次拍攝。
- Ultra 5 245：`245qs_bare_0` 一張圖裡有兩顆，批號都是 V448H036，算作一組；加上 u245a，**共 2 個獨立實體**。
