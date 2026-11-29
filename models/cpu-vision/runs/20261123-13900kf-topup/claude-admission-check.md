# Claude 入庫核對：i9-13900KF topup（2026-11-23）

結果：**通過**

- **copies**：8/8 個正式副本重算 SHA256，都和 manifest 一致，也都對應到 review-request 中 1、3、4、8、9、10 原圖及 8、10 裁切；沒有缺少，也沒有多出的檔案。
- **entityGroups**：1、3、4、9 各自一組；8 原圖、8 裁切、10 原圖、10 裁切共用 user13900kf-08:L324E903，全部在 train。
- **derivedFrom**：兩張裁切的 derivedFrom 分別是 user13900kf-08 和 user13900kf-10，kind=盒裝開窗裁切，claudeVerdict=pass-derivative。
- **splitPlan**：split-plan 前 1502 列和 20261121-newbatch67/split-manifest-v4.json 完全相同；新增 8 列全部是 train；沒有新增 holdout。基底中有 7 個 jointGroup 同時出現 split=None（排除列）和 train/test，這是原本就有的排除列，和本次無關。
- **formalCount**：正式資料夾（不含 _待審）共 1510 張，等於 1502 + 8。
- **protected**：protected-before.json 列出的 248 個檔案重算 SHA，0 個有變動。
- **gitTracked**：模型、網站和辨識腳本在 git 中沒有新的變動；public/nmdwsm.db 在本次開始前就已是修改狀態，和本次無關。

## 備註

- independentUnitVerified 仍為 false，5 個群組不代表已證實是 5 顆不同的實體。
- trainable=true 只表示可供未來訓練使用；本次沒有執行訓練。
