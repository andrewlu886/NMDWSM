# 訓練前已確認的新增圖片分歧

以下3張先隔離；原圖與原來源紀錄保留，不自動改標或用於訓練。此表是訓練前的已確認部分，完整67張複核仍由Claude整理。

| 圖片 | 收集標籤 | 舊模型Top-1（排序候選） | Claude判斷 | Codex複核／理由 |
|---|---|---|---|---|
| [web_20261116_ts9950_6.jpg](C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_6.jpg) | R9-9950X3D2 | R9-7900X3D | R9-7950X3D | CPU上可讀7950X3D；原收集標籤9950X3D2錯誤。 |
| [web_20261116_ts9950_7.jpg](C:/Users/leo20/Desktop/cpu訓練/R9-9950X3D2/盒裝/web_20261116_ts9950_7.jpg) | R9-9950X3D2 | i7-12700K | R9-9950X3D | CPU上可讀9950X3D，沒有2也沒有Dual Edition。 |
| [web_20261116_cpu_images_i512600_box_4.jpg](C:/Users/leo20/Desktop/cpu訓練/i5-12600/盒裝/web_20261116_cpu_images_i512600_box_4.jpg) | i5-12600 | i7-12700KF | unknown: SKU/S-spec conflict | CPU寫i5-12600，但S-spec為SRL4T；Intel原廠SRL4T對應12600K，12600為SRL5T。不能直接改為K，先隔離。 |

舊模型不支援這批10個新增型號，上表Top-1只是其既有類別候選，不代表標籤證據。

Intel規格對照：[原廠1](https://www.intel.com/content/www/us/en/products/sku/134589/intel-core-i512600k-processor-20m-cache-up-to-4-90-ghz/ordering.html)、[原廠2](https://www.intel.com/content/www/us/en/products/sku/96149/intel-core-i512600-processor-18m-cache-up-to-4-80-ghz/ordering.html)

逐張雜湊、模型排序分數及審閱來源見 pretraining-disagreements.json。
