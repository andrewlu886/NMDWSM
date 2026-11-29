# 分組與切分 v2（加入補圖與舊圖複核）

v1 的檔案（`split-manifest.json`、`split-plan.md`）保留不動。v2 輸出到 `split-manifest-v2.json`，執行紀錄在 `split-v2.log`。

產生指令：

```
python scripts/cpu_vision/integration_split.py --data C:/Users/leo20/Desktop/cpu訓練 --run models/cpu-vision/runs/20261121-newbatch67 --manifest manifest-new67.json --manifest <repo>/models/cpu-vision/runs/20261121-topup8/manifest-topup8-claude.json --legacy-review legacy-train-review.json --legacy-revisions legacy-train-review-revisions.json --out split-manifest-v2.json
```

## 和 v1 的差別

1. **套用方案 C 的舊圖複核與第 35 封的修正**：舊訓練圖從 761 張減為 577 張。保留的 577 張中，553 張由 Claude 目視確認，24 張原本就已人工核實。舊驗證和測試完全沒動。
2. **加入補圖 17 張**：16 張只放進訓練集。這些是既有型號，評估由凍結的舊驗證和測試集負責。`i129a` 因為背景被數位去除，等你決定遮碼與修圖政策，暫不使用。補圖刻意不參與隨機切分，所以 67 張新圖的切分和 v1 完全一樣（變動 0 張）。

## 防外洩檢查（全部為 0）

同一聯合組跨切分 0、同 SHA 跨切分 0、同像素雜湊跨切分 0、舊圖被移到其他切分 0、新圖進入舊固定測試集 0、不可用的新圖被分進切分 0。

補圖與 1469 張舊圖、67 張新圖比對後，沒有新的近似重複；近似配對仍只有 v1 的那 4 對。

## 8 個補圖型號的訓練覆蓋

| 型號 | 訓練圖 | 獨立組 |
|---|---:|---:|
| R7-5700 | 3 | 3 |
| R5-5600XT | 3 | 3 |
| R7-9850X3D | 3 | 3 |
| Ultra 9 285K | 3 | 3 |
| Ultra 5 225 | 3 | 3 |
| Ultra 5 235 | 3 | 3 |
| Ultra 5 250K Plus | 3 | 3 |
| i9-12900K | 2 | 2（若允許 `i129a` 則為 3） |

## 仍少於 3 組訓練資料的型號

R5-4600G、R5-9500F、R9-9950X3D2、Ultra 5 245、Ultra 5 250KF Plus、Ultra 7 270K Plus、Ultra 9 285、i5-13600、i9-12900K、i9-14900F、i9-14900KS 各 2 組；i5-14600 只有 1 組。

其中 R9-9950X3D2、Ultra 5 245、Ultra 9 285、i5-13600、i9-14900F、i5-14600 是 67 張新批次的型號，另外 3 組以上的資料已切去測試或驗證。
