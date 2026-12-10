// Price check for precise CPU/GPU searches. A listing far below the model's reference price is usually a
// placeholder ('詢價' NT$888 for an RTX 5090) or an accessory. High prices, such as cross-border resales,
// are a real asking price in the used market and stay. References, in order:
//   new  — median of the trusted shops' new listings in the same search (3+), else the site's price tables;
//   used — median of the sold listings exported by the local used-sales collector (3+ sales).
// Each side falls back on the other with a fixed used/new ratio. With neither, prices far below the rest
// of the results are dropped.
const fs = require('node:fs');
const path = require('node:path');
const policy = require('../../public/market-search-policy');
const { intelCpuPricingModels, amdGpuPricingModels } = require('../data/hardware-catalog');

const SOLD_SUMMARY = path.join(__dirname, '../../data/used-sales-price-summary.json');
const TRUSTED_SHOPS = new Set(['欣亞', 'PChome', 'Momo', 'Yahoo購物']);
const LOW = 0.4;
const USED_SHARE = 0.6;
const FALLBACK_LOW = 0.25;
const FALLBACK_MIN_LISTINGS = 5;

function modelKey(text) {
  return policy.models(text)[0]?.model || null;
}

// The reference key of a search: 'i5-12400' → 'i512400', shorthand '7800x3d' → 'ryzen77800x3d'.
function targetKey(keyword) {
  const target = policy.intent(keyword);
  if (target.kind !== 'model' || !['part_cpu', 'part_gpu'].includes(target.category)) return null;
  return target.numeric ? modelKey(policy.storeQueries(keyword).at(-1)) : target.model;
}

let tablePrices;
function newPriceTable() {
  if (!tablePrices) {
    tablePrices = new Map();
    for (const row of intelCpuPricingModels) {
      const key = modelKey(row.canonicalModel);
      if (key) tablePrices.set(key, row.referencePriceNtd);
    }
    for (const row of amdGpuPricingModels) {
      const key = modelKey(row.canonicalModel);
      if (key) tablePrices.set(key, row.launchPriceNtd);
    }
  }
  return tablePrices;
}

let soldCache = { mtimeMs: null, prices: new Map() };
function soldPrices(file = SOLD_SUMMARY) {
  try {
    const { mtimeMs } = fs.statSync(file);
    if (mtimeMs !== soldCache.mtimeMs) {
      const summary = JSON.parse(fs.readFileSync(file, 'utf8'));
      soldCache = { mtimeMs, prices: new Map(Object.entries(summary.models || {}).map(([key, value]) => [key, value.median])) };
    }
  } catch (error) {
    if (error.code !== 'ENOENT') console.warn(`[參考價] 無法讀取二手成交摘要：${error.message}`);
    soldCache = { mtimeMs: null, prices: new Map() };
  }
  return soldCache.prices;
}

function median(values) {
  const sorted = values.filter(value => Number.isFinite(value) && value > 0).sort((a, b) => a - b);
  if (!sorted.length) return null;
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : Math.round((sorted[middle - 1] + sorted[middle]) / 2);
}

// isUsed: whether a listing is judged against the used reference. fromUsedSource: listings from the
// used-only forums, left out of the no-reference fallback so 全部/新品/二手 judge each listing alike.
function checkPrices(items, keyword, { priceOf, isUsed, fromUsedSource, newPrices = newPriceTable(), usedPrices = soldPrices() }) {
  const key = targetKey(keyword);
  if (!key) return { kept: items, outliers: [], reference: null };
  const shop = median(items.filter(item => TRUSTED_SHOPS.has(item.platform) && !isUsed(item)).map(priceOf));
  const shopCount = items.filter(item => TRUSTED_SHOPS.has(item.platform) && !isUsed(item)).length;
  const newRef = shopCount >= 3 ? shop : newPrices.get(key) ?? null;
  // A sold median above the new price comes from mislabeled sales (whole PCs filed under the CPU) and is ignored.
  const soldMedian = usedPrices.get(key) ?? null;
  const usedRef = soldMedian && !(newRef && soldMedian > newRef) ? soldMedian : null;
  const reference = {
    newPrice: newRef ?? (usedRef ? Math.round(usedRef / USED_SHARE) : null),
    usedPrice: usedRef ?? (newRef ? Math.round(newRef * USED_SHARE) : null),
    newSource: shopCount >= 3 ? 'shops' : newPrices.has(key) ? 'table' : usedRef ? 'estimated' : null,
    usedSource: usedRef ? 'sold' : newRef ? 'estimated' : null
  };
  const pool = items.filter(item => !fromUsedSource(item));
  const fallback = !reference.newPrice && pool.length >= FALLBACK_MIN_LISTINGS ? median(pool.map(priceOf)) : null;
  const kept = [], outliers = [];
  for (const item of items) {
    const price = priceOf(item);
    const base = isUsed(item) ? reference.usedPrice : reference.newPrice;
    let check = null;
    if (base) check = price < base * LOW ? 'low' : null;
    else if (fallback && price < fallback * FALLBACK_LOW) check = 'low';
    if (check) outliers.push({ ...item, priceCheck: check });
    else kept.push(item);
  }
  return { kept, outliers, reference: reference.newPrice || reference.usedPrice ? reference : null };
}

module.exports = { checkPrices, targetKey, soldPrices, newPriceTable, LOW };
