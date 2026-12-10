const test = require('node:test');
const assert = require('node:assert/strict');
const { checkPrices } = require('../src/services/price-reference');
const { searchProductsWithMeta } = require('./helpers/market-search');

const listing = (name, price, platform = '露天', extra = {}) => ({ name, price, platform, url: `https://example.com/${encodeURIComponent(name)}/${price}`, ...extra });
const options = (newPrices = new Map(), usedPrices = new Map()) => ({
  priceOf: item => Number(item.price), isUsed: item => item.condition === 'used',
  fromUsedSource: item => item.source === 'ptt', newPrices, usedPrices
});

test('listings far below the reference price are hidden; resales above it stay; shops set the new price', () => {
  const items = [
    listing('RTX 3060 A', 15990, 'PChome'), listing('RTX 3060 B', 15890, 'Momo'), listing('RTX 3060 C', 16090, '欣亞'),
    listing('RTX 3060 轉售', 46000), listing('RTX 3060 詢價', 888),
    listing('RTX 3060 二手', 6000, 'PTT 硬體版', { condition: 'used', source: 'ptt' }),
    listing('RTX 3060 二手太貴', 14000, '露天', { condition: 'used' })
  ];
  const result = checkPrices(items, 'RTX3060', options(new Map(), new Map([['rtx3060', 6000]])));
  assert.deepEqual(result.reference, { newPrice: 15990, usedPrice: 6000, newSource: 'shops', usedSource: 'sold' });
  assert.deepEqual(result.outliers.map(item => [item.name, item.priceCheck]), [['RTX 3060 詢價', 'low']]);
  // A cross-border resale is a real asking price in the used market.
  assert.ok(result.kept.some(item => item.name === 'RTX 3060 轉售'));
  assert.ok(result.kept.some(item => item.name === 'RTX 3060 二手太貴'));
});

test('the price tables stand in for shops, and a sold median above the new price is ignored', () => {
  const tables = new Map([['i714700', 11800], ['i513400', 7800]]);
  const sold = new Map([['i513400', 13000]]);
  const cpu = checkPrices([listing('i7-14700 盒裝', 25500), listing('i7-14700 特價', 980)], 'i7-14700', options(tables));
  assert.deepEqual(cpu.outliers.map(item => item.name), ['i7-14700 特價']);
  const mislabeled = checkPrices([listing('i5-13400 二手', 4000, '露天', { condition: 'used' })], 'i5-13400', options(tables, sold));
  assert.equal(mislabeled.reference.usedPrice, Math.round(7800 * 0.6), 'falls back on the new price instead of the mislabeled sold median');
  assert.equal(mislabeled.outliers.length, 0);
});

test('without any reference only prices far below the rest are hidden, and other searches are untouched', () => {
  const cards = [870, 888, 278090, 279090, 290100, 300000, 314438].map((price, index) => listing(`RTX 5090 #${index}`, price));
  const result = checkPrices(cards, 'RTX5090', options());
  assert.equal(result.reference, null);
  assert.deepEqual(result.outliers.map(item => item.price), [870, 888]);
  assert.equal(checkPrices(cards.slice(2, 4), 'RTX5090', options()).outliers.length, 0, 'too few listings to judge');
  assert.equal(checkPrices(cards, '記憶體', options()).outliers.length, 0, 'only CPU and GPU model searches are checked');
});

test('全部, 新品 and 二手 hide the same listings, so the views still add up', async () => {
  const retail = [
    listing('Intel Core i7-14700 盒裝處理器', '11700', 'PChome'), listing('Core i7-14700 中央處理器 盒裝', '12190', 'PChome'),
    listing('i7-14700 正顯版 處理器', '19500'), listing('全新拆機 I7-14700 正式版 CPU', '25500'),
    listing('i7-14700 處理器 特價', '999'), listing('拆機 i7-14700 CPU', '888')
  ];
  const run = async condition => {
    const result = await searchProductsWithMeta({ keyword: 'i7-14700', platforms: 'pchome,ruten', precise: true, condition }, {
      getMarketData: async () => ({ products: retail, meta: {} }),
      priceReferences: { newPrices: new Map([['i714700', 11800]]), usedPrices: new Map() }
    });
    return { shown: result.data.map(item => item.price).sort(), hidden: result.meta.priceOutliers.length };
  };
  const [all, fresh, used] = await Promise.all([run(), run('new'), run('used')]);
  assert.deepEqual([...fresh.shown, ...used.shown].sort(), all.shown);
  assert.deepEqual(all.shown, ['11700', '12190', '19500', '25500']);
  // Each placeholder price is hidden in 全部 and in the one view it belongs to.
  assert.deepEqual([all.hidden, fresh.hidden, used.hidden], [2, 1, 1]);
});
