# CPU 官方識別碼查核（2026-11-22）

已逐筆處理 118 組觀察碼：113 組與原廠一致、3 組對應別的型號、2 組未核實。114/114 類都有官方識別碼，正式查表共 202 個碼（含盒裝、散片、MPK 與 3 個觀察碼實際對應的範圍外型號）。

正式檔為純 `{code: {sku, url}}`，不含 unverified 或說明鍵；未核實另存在同一 run 的 official-sku-codes-unverified.json。來源和 stepping 在本目錄 official-code-evidence.json / official-codes-by-model.json。

## 必須隔離的觀察對照

| 識別碼 | 圖片觀察標籤 | 官方結果 | 處理 |
|---|---|---|---|
| 100-000000010 | R5-7600 | [Threadripper-3960X](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-threadripper/ryzen-threadripper-3000-series/amd-ryzen-threadripper-3960x.html) | 拒用原對照；實際型號不在 114 類內 |
| SRL4E | i9-12900 | 未核實 | 不得採用此碼 |
| SRL4X | i5-12400F | [i5-12490F](https://www.intel.com/content/www/us/en/products/sku/134588/intel-core-i512490f-processor-20m-cache-up-to-4-60-ghz/ordering.html) | 拒用原對照；實際型號不在 114 類內 |
| SRL63 | i3-12100 | [i3-12100F](https://www.intel.com/content/www/us/en/products/sku/132223/intel-core-i312100f-processor-12m-cache-up-to-4-30-ghz/ordering.html) | 拒用原對照；實際型號不在 114 類內 |
| SRN26 | i3-14100 | 未核實 | 不得採用此碼 |

正式查表保留這 3 個範圍外的真實型號，方便偵測錯標及回覆不支援。呼叫端必須先檢查 `sku in metadata.labels`，不得把範圍外型號映射到最接近的現有類別。圖片及既有審查記錄均未改動。

## 完整性與使用邊界

查核日官方訂購/規格頁列出的全部生產 S-spec/stepping 與 AMD Tray/Boxed/MPK Product IDs；未宣稱涵蓋官方未公開或已移除的歷史碼。

部分舊型號的官方規格位於 AMD 該產品 Drivers and Downloads 頁之 Specifications/Product IDs，未使用驅動程式版本或下載任何套件。

四字元 Q 開頭碼屬 QDF 工程樣品，不混入生產 S-spec；另存 intel-qdf-codes.json。
Intel 對 S-spec 與 QDF 的定義見[原廠說明](https://www.intel.com/content/dam/www/public/us/en/documents/specification-updates/atom-c2000-family-spec-update.pdf)。

所有 AMD 碼保留前綴與尾碼，不將 100-100…BOX 推算成 100-000…；型號標籤的 PRO 位置、X3D2 Dual Edition 簡寫只在明確的產品對照中使用。Intel 同一型號多個 stepping 分別列出，含頁面上的 Retired and discontinued。

## 114 類官方碼（括號為 Intel stepping）

| 型號 | S-spec / OPN / 產品 ID | 原廠來源 |
|---|---|---|
| R3-3200G | YD3200C5FHBOX, YD3200C5FHMPK, YD3200C5M4MFH | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-3000-series/amd-ryzen-3-3200g.html) |
| R3-4100 | 100-000000510, 100-100000510BOX | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-4000-series/amd-ryzen-3-4100.html) |
| R3-4350G-PRO | 100-000000148, 100-100000148MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-pro/ryzen-pro-4000-series/amd-ryzen-3-pro-4350g.html) |
| R5-3400G | YD3400C5FHSBX, YD3400C5FHSPK, YD3400C5M4MFH | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-3000-series/amd-ryzen-5-3400g.html) |
| R5-3600 | 100-000000031, 100-100000031BOX, 100-100000031MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-3000-series/amd-ryzen-5-3600.html) |
| R5-4500 | 100-000000644, 100-100000644BOX | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-4000-series/amd-ryzen-5-4500.html) |
| R5-4600G | 100-000000147, 100-100000147BOX | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-4000-series/amd-ryzen-5-4600g.html) |
| R5-5500 | 100-000000457, 100-100000457BOX | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5500.html) |
| R5-5500GT | 100-000001489, 100-100001489BOX, 100-100001489MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5500gt.html) |
| R5-5500X3D | 100-000001504 | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-5-5500x3d.html) |
| R5-5600 | 100-000000927, 100-100000927BOX | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5600.html) |
| R5-5600G | 100-000000252, 100-100000252BOX, 100-100000252MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5600g.html) |
| R5-5600GT | 100-000001488, 100-100001488BOX, 100-100001488MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5600gt.html) |
| R5-5600X | 100-000000065, 100-100000065BOX | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-5-5600x.html) |
| R5-5600XT | 100-000001585 | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-5-5600xt.html) |
| R5-7500F | 100-000000597, 100-100000597BOX, 100-100000597MPK | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-5-7500F.html) |
| R5-7600 | 100-000001015, 100-100001015BOX | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-5-7600.html) |
| R5-7600X | 100-000000593, 100-100000593WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-5-7600x.html) |
| R5-8400F | 100-000001591, 100-100001591BOX, 100-100001591CBX, 100-100001591CPK, 100-100001591MPK | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/8000-series/amd-ryzen-5-8400f.html) |
| R5-8500G | 100-000000931, 100-000001491, 100-100000931BOX, 100-100000931MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-8000-series/amd-ryzen-5-8500G.html) |
| R5-8600G | 100-000001237, 100-100001237BOX, 100-100001237MPK | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/8000-series/amd-ryzen-5-8600g.html) |
| R5-9500F | 100-000001406 | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-5-9500F.html) |
| R5-9600 | 100-000000718, 100-100000718BOX | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-5-9600.html) |
| R5-9600X | 100-000001405, 100-100001405WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-5-9600x.html) |
| R7-4750G-PRO | 100-000000145 | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-pro/ryzen-pro-4000-series/amd-ryzen-7-pro-4750g.html) |
| R7-5700 | 100-000000743, 100-100000743CSX, 100-100000743HPK, 100-100000743SBX, 100-100000743SPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-7-5700.html) |
| R7-5700G | 100-000000263, 100-100000263BOX, 100-100000263MPK | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-7-5700g.html) |
| R7-5700X | 100-000000926, 100-100000926KPK, 100-100000926NPK, 100-100000926WOF, 100-100000926WOZ | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-7-5700x.html) |
| R7-5700X3D | 100-000001503, 100-100001503, 100-100001503WOF | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-7-5700x3d.html) |
| R7-5800X | 100-000000063, 100-100000063WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-7-5800x.html) |
| R7-5800X3D | 100-000000651, 100-100000651POF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-7-5800x3d.html) |
| R7-5800XT | 100-000001582, 100-100001582CPK, 100-100001582MPK, 100-100001582WOF, 100-100001582WOZ | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-7-5800xt.html) |
| R7-7700 | 100-000000592, 100-100000592SBX, 100-100000592SPK, 100-100000592WOZ | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-7-7700.html) |
| R7-7700X | 100-000000591, 100-100000591WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-7-7700x.html) |
| R7-7800X3D | 100-000000910, 100-100000910WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-7-7800X3d.html) |
| R7-8700F | 100-000001590, 100-100001590BOX, 100-100001590CBX, 100-100001590CPK, 100-100001590MPK | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/8000-series/amd-ryzen-7-8700f.html) |
| R7-9700X | 100-000001404, 100-100001404WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-7-9700X.html) |
| R7-9800X3D | 100-000001084, 100-100001084WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-7-9800x3d.html) |
| R7-9850X3D | 100-000001973, 100-100001973WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-7-9850x3d.html) |
| R9-5900X | 100-000000061, 100-100000061WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/5000-series/amd-ryzen-9-5900x.html) |
| R9-7900 | 100-000000590, 100-100000590WOF, 100-100000590WOZ | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-9-7900.html) |
| R9-7900X | 100-000000589, 100-100000589WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-9-7900x.html) |
| R9-7900X3D | 100-000000909, 100-100000909WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-9-7900x3d.html) |
| R9-7950X | 100-000000514, 100-100000514WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-9-7950x.html) |
| R9-7950X3D | 100-000000908, 100-100000908WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/7000-series/amd-ryzen-9-7950x3d.html) |
| R9-9900X | 100-000000662, 100-100000662WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-9-9900x.html) |
| R9-9900X3D | 100-000001368, 100-100001368WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-9-9900X3D.html) |
| R9-9950X | 100-000001277, 100-100001277WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-9-9950x.html) |
| R9-9950X3D | 100-000000719, 100-100000719WOF | [原廠](https://www.amd.com/en/products/processors/desktops/ryzen/9000-series/amd-ryzen-9-9950x3d.html) |
| R9-9950X3D2 | 100-000001978, 100-100001978WOF | [原廠](https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-9000-series/amd-ryzen-9-9950x3d2-dual-edition.html) |
| Ultra 5 225 | SRQCZ (B0), SRVF7 (A0), SRVF7 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241070/intel-core-ultra-5-processor-225-20m-cache-up-to-4-90-ghz/ordering.html) |
| Ultra 5 225F | SRQD2 (B0), SRVF9 (A0), SRVF9 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241069/intel-core-ultra-5-processor-225f-20m-cache-up-to-4-90-ghz/ordering.html) |
| Ultra 5 235 | SRQAS (A0), SRQAS (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241674/intel-core-ultra-5-processor-235-24m-cache-up-to-5-00-ghz/ordering.html) |
| Ultra 5 245 | SRVFE (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241876/intel-core-ultra-5-processor-245-24m-cache-up-to-5-10-ghz/ordering.html) |
| Ultra 5 245K | SRQCT (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241067/intel-core-ultra-5-processor-245k-24m-cache-up-to-5-20-ghz/ordering.html) |
| Ultra 5 245KF | SRQCY (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241066/intel-core-ultra-5-processor-245kf-24m-cache-up-to-5-20-ghz/ordering.html) |
| Ultra 5 250K Plus | SA4UZ (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/245694/intel-core-ultra-5-processor-250k-plus-30m-cache-up-to-5-30-ghz/ordering.html) |
| Ultra 5 250KF Plus | SA4V3 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/245689/intel-core-ultra-5-processor-250kf-plus-30m-cache-up-to-5-30-ghz/ordering.html) |
| Ultra 7 265F | SRQCV (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241064/intel-core-ultra-7-processor-265f-30m-cache-up-to-5-30-ghz/ordering.html) |
| Ultra 7 265K | SRQCW (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241063/intel-core-ultra-7-processor-265k-30m-cache-up-to-5-50-ghz/ordering.html) |
| Ultra 7 265KF | SRQCU (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241062/intel-core-ultra-7-processor-265kf-30m-cache-up-to-5-50-ghz/ordering.html) |
| Ultra 7 270K Plus | SA4V6 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/245692/intel-core-ultra-7-processor-270k-plus-36m-cache-up-to-5-50-ghz/ordering.html) |
| Ultra 9 285 | SRQD4 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241061/intel-core-ultra-9-processor-285-36m-cache-up-to-5-60-ghz/ordering.html) |
| Ultra 9 285K | SRQD5 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/241060/intel-core-ultra-9-processor-285k-36m-cache-up-to-5-70-ghz/ordering.html) |
| i3-12100 | SRL62 (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134584/intel-core-i312100-processor-12m-cache-up-to-4-30-ghz/ordering.html) |
| i3-13100 | SRMBU (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230575/intel-core-i313100-processor-12m-cache-up-to-4-50-ghz/ordering.html) |
| i3-13100F | SRMBV (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230576/intel-core-i313100f-processor-12m-cache-up-to-4-50-ghz/ordering.html) |
| i3-14100 | SRMX1 (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236774/intel-core-i3-processor-14100-12m-cache-up-to-4-70-ghz/ordering.html) |
| i3-14100F | SRMX2 (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236786/intel-core-i3-processor-14100f-12m-cache-up-to-4-70-ghz/ordering.html) |
| i5-12400 | SRL4V (C0), SRL5Y (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134586/intel-core-i512400-processor-18m-cache-up-to-4-40-ghz/ordering.html) |
| i5-12400F | SRL4W (C0), SRL5Z (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134587/intel-core-i512400f-processor-18m-cache-up-to-4-40-ghz/ordering.html) |
| i5-12500 | SRL5V (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/96144/intel-core-i512500-processor-18m-cache-up-to-4-60-ghz/ordering.html) |
| i5-12600 | SRL5T (H0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/96149/intel-core-i512600-processor-18m-cache-up-to-4-80-ghz/ordering.html) |
| i5-12600K | SRL4T (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134589/intel-core-i512600k-processor-20m-cache-up-to-4-90-ghz/ordering.html) |
| i5-12600KF | SRL4U (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134590/intel-core-i512600kf-processor-20m-cache-up-to-4-90-ghz/ordering.html) |
| i5-13400 | SRMBF (B0), SRMBP (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230495/intel-core-i513400-processor-20m-cache-up-to-4-60-ghz/ordering.html) |
| i5-13400F | SRMBG (B0), SRMBN (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230501/intel-core-i513400f-processor-20m-cache-up-to-4-60-ghz/ordering.html) |
| i5-13500 | SRMBM (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230580/intel-core-i513500-processor-24m-cache-up-to-4-80-ghz/ordering.html) |
| i5-13600 | SRMBS (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230574/intel-core-i513600-processor-24m-cache-up-to-5-00-ghz/ordering.html) |
| i5-13600K | SRMBD (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230493/intel-core-i513600k-processor-24m-cache-up-to-5-10-ghz/ordering.html) |
| i5-13600KF | SRMBE (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230494/intel-core-i513600kf-processor-24m-cache-up-to-5-10-ghz/ordering.html) |
| i5-14400 | SRN3Q (C0), SRN46 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236788/intel-core-i5-processor-14400-20m-cache-up-to-4-70-ghz/ordering.html) |
| i5-14400F | SRN3R (C0), SRN47 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236777/intel-core-i5-processor-14400f-20m-cache-up-to-4-70-ghz/ordering.html) |
| i5-14500 | SRN3T (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236784/intel-core-i5-processor-14500-24m-cache-up-to-5-00-ghz/ordering.html) |
| i5-14600 | SRN44 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236845/intel-core-i5-processor-14600-24m-cache-up-to-5-20-ghz/ordering.html) |
| i5-14600K | SRN43 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236799/intel-core-i5-processor-14600k-24m-cache-up-to-5-30-ghz/ordering.html) |
| i5-14600KF | SRN42 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236778/intel-core-i5-processor-14600kf-24m-cache-up-to-5-30-ghz/ordering.html) |
| i7-12700 | SRL4Q (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134591/intel-core-i712700-processor-25m-cache-up-to-4-90-ghz/ordering.html) |
| i7-12700F | SRL4R (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134592/intel-core-i712700f-processor-25m-cache-up-to-4-90-ghz/ordering.html) |
| i7-12700K | SRL4N (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134594/intel-core-i712700k-processor-25m-cache-up-to-5-00-ghz/ordering.html) |
| i7-12700KF | SRL4P (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134595/intel-core-i712700kf-processor-25m-cache-up-to-5-00-ghz/ordering.html) |
| i7-13700 | SRMBA (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230490/intel-core-i713700-processor-30m-cache-up-to-5-20-ghz/ordering.html) |
| i7-13700F | SRMBB (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230491/intel-core-i713700f-processor-30m-cache-up-to-5-20-ghz/ordering.html) |
| i7-13700K | SRMB8 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230500/intel-core-i713700k-processor-30m-cache-up-to-5-40-ghz/ordering.html) |
| i7-13700KF | SRMB9 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230489/intel-core-i713700kf-processor-30m-cache-up-to-5-40-ghz/ordering.html) |
| i7-14700 | SRN40 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236781/intel-core-i7-processor-14700-33m-cache-up-to-5-40-ghz/ordering.html) |
| i7-14700F | SRN3Z (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236854/intel-core-i7-processor-14700f-33m-cache-up-to-5-40-ghz/ordering.html) |
| i7-14700K | SRN3X (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236783/intel-core-i7-processor-14700k-33m-cache-up-to-5-60-ghz/ordering.html) |
| i7-14700KF | SRN3Y (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236789/intel-core-i7-processor-14700kf-33m-cache-up-to-5-60-ghz/ordering.html) |
| i9-12900 | SRL4K (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134597/intel-core-i912900-processor-30m-cache-up-to-5-10-ghz/ordering.html) |
| i9-12900F | SRL4L (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134598/intel-core-i912900f-processor-30m-cache-up-to-5-10-ghz/ordering.html) |
| i9-12900K | SRL4H (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134599/intel-core-i912900k-processor-30m-cache-up-to-5-20-ghz/ordering.html) |
| i9-12900KF | SRL4J (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/134600/intel-core-i912900kf-processor-30m-cache-up-to-5-20-ghz/ordering.html) |
| i9-12900KS | SRLDD (C0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/225916/intel-core-i912900ks-processor-30m-cache-up-to-5-50-ghz/ordering.html) |
| i9-13900 | SRMB6 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230499/intel-core-i913900-processor-36m-cache-up-to-5-60-ghz/ordering.html) |
| i9-13900F | SRMB7 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230502/intel-core-i913900f-processor-36m-cache-up-to-5-60-ghz/ordering.html) |
| i9-13900K | SRMBH (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230496/intel-core-i913900k-processor-36m-cache-up-to-5-80-ghz/ordering.html) |
| i9-13900KF | SRMBJ (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/230497/intel-core-i913900kf-processor-36m-cache-up-to-5-80-ghz/ordering.html) |
| i9-13900KS | SRMBX (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/232167/intel-core-i913900ks-processor-36m-cache-up-to-6-00-ghz/ordering.html) |
| i9-14900 | SRN3V (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236793/intel-core-i9-processor-14900-36m-cache-up-to-5-80-ghz/ordering.html) |
| i9-14900F | SRN3W (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236853/intel-core-i9-processor-14900f-36m-cache-up-to-5-80-ghz/ordering.html) |
| i9-14900K | SRN48 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236773/intel-core-i9-processor-14900k-36m-cache-up-to-6-00-ghz/ordering.html) |
| i9-14900KF | SRN49 (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/236787/intel-core-i9-processor-14900kf-36m-cache-up-to-6-00-ghz/ordering.html) |
| i9-14900KS | SRN7R (B0) | [原廠](https://www.intel.com/content/www/us/en/products/sku/237504/intel-core-i9-processor-14900ks-36m-cache-up-to-6-20-ghz/ordering.html) |
