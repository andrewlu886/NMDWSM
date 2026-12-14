// 首頁「二手價 vs. 新品發售價折價幅度分析」型號選單不列的型號：2022/1–2026/10 的 56 份原價屋估價頁快照
// （Codex 2026-12-13 補圖範圍，Claude 逐列複核）都找不到完全相符的商品列，沒有可核實的商品圖。
// 只影響這個選單；參考價仍留在資料庫，價格分佈圖與二手估價照常使用。
const HOMEPAGE_DISCOUNT_EXCLUSIONS = Object.freeze([
  ['gpu', 'ASUS', 'ROG-STRIX-RTX3090-24G-GAMING', '快照只有超頻版 O24G'],
  ['gpu', 'ASUS', 'ROG-STRIX-RTX3090-24G-WHITE', '快照只有超頻版 O24G-WHITE'],
  ['gpu', 'EVGA', 'RTX3090 FTW3 ULTRA', '快照沒有任何 EVGA 商品'],
  ['gpu', 'EVGA', 'RTX3090 FTW3 ULTRA HYBRID GAMING', '快照沒有任何 EVGA 商品'],
  ['gpu', 'EVGA', 'RTX3090 FTW3 ULTRA HYDRO COPPER GAMING', '快照沒有任何 EVGA 商品'],
  ['gpu', 'EVGA', 'RTX3090 KINGPIN HYBRID COPPER GAMING', '快照沒有任何 EVGA 商品'],
  ['gpu', 'EVGA', 'RTX3090 KINGPIN HYBRID GAMING', '快照沒有任何 EVGA 商品'],
  ['gpu', 'EVGA', 'RTX3090 XC3 ULTRA HYBRID GAMING', '快照沒有任何 EVGA 商品'],
  ['gpu', 'ZOTAC', 'RTX5080 SOLID CORE OC 20th Anniversary Edition', '快照只有一般版 SOLID CORE OC']
].map(([category, brand, model, reason]) => Object.freeze({ category, brand, model, reason })));

module.exports = { HOMEPAGE_DISCOUNT_EXCLUSIONS };
