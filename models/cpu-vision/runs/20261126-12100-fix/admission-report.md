# i3-12100 型號/S-spec不符停用與補圖

新圖：`C:\Users\leo20\Desktop\cpu訓練\i3-12100\散片\i3-12100_散片_039.png`
SHA-256：`e468b19ce2b7c314aab33eeaddab224161890fc1b9b33883f563aaf844b9ac4c`

新 plan：`C:\Users\leo20\Documents\GitHub\NMDWSM\models\cpu-vision\runs\20261126-12100-fix\split-plan.json`
SHA-256：`efbc942985c64bd41f46f773350cfe3511cbe211257db594f08133919a7d3d5a`

總1637列。僅修改既有第7列（zero-based）並追加第1636列；其餘1635列逐列逐欄相同。
原_017列 split: train → null，新增 excludedReason=`S-spec SRL63 belongs to i3-12100F; label/S-spec mismatch, likely relabelled`、excludedBy=`user-decision-20261126`；其他欄位不變。
新圖_039.png追加train。散片可用來源組6→6，train4→4。
Protected 7063檔 changed=0 / missing=0 / unexpectedAdded=0（授權新複本除外）。
正式及全部待審指紋去重0命中；FPO不重複指定六碼及其他已讀碼。
_016.jpg圖檔與test列完全未變；_017.jpg實體檔案及所有舊圖、既有runs、模型、網站均未變。未刪移、安裝、訓練或commit/push。
