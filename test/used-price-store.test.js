// The website's used price archive: references read from the exported file, and records kept in the site database.
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const sqlite3 = require('sqlite3');

const directory = fs.mkdtempSync(path.join(os.tmpdir(), 'nmdwsm-used-price-'));
process.env.DB_PATH = path.join(directory, 'site.db');
const db = require('../public/db');
const { judgeListing, buildReferenceIndex } = require('../src/services/used-price-archive');
const { loadUsedPriceReferences } = require('../src/services/used-price-references');

// public/db.js keeps its connection open for the process, so Windows may refuse to delete the file until it exits.
test.after(() => { try { fs.rmSync(directory, { recursive: true, force: true }); } catch { /* left in the OS temp folder */ } });

const exec = (file, sql) => new Promise((resolve, reject) => {
  const connection = new sqlite3.Database(file);
  connection.exec(sql, error => connection.close(() => (error ? reject(error) : resolve())));
});

// Five verified i5-13600K sales before the listings below.
const references = buildReferenceIndex(Array.from({ length: 5 }, (_, i) => ({
  category: 'cpu', canonical: 'i5-13600K', price: 5500, postedAt: '2026-06-01T00:00:00.000Z', url: `sold:${i}`, entity: `sold:${i}`
})));
const seen = (name, price, extra = {}) => judgeListing({ platform: '露天', name, price, url: 'https://www.ruten.com.tw/item/show?22611112222333', ...extra },
  'i5-13600K', { references, observedAt: '2026-12-01T00:00:00.000Z' });

test('the exported references give dated sales and the exact card; a missing or broken file leaves prices unjudged', () => {
  const file = path.join(directory, 'references.json');
  fs.writeFileSync(file, JSON.stringify({
    generatedAt: '2026-12-22T00:00:00.000Z',
    rows: [{ category: 'cpu', canonical: 'i5-13600K', price: 5500, postedAt: '2026-06-01T00:00:00.000Z', url: 'u', entity: 'e' }],
    scope: { items: [{ key: 'gpu:MSIRTX50608GVENTUS2XOC', category: 'gpu', canonical: 'msi rtx5060 8g ventus 2x oc', aliases: ['MSIRTX50608GVENTUS2XOC', 'RTX50608GVENTUS2XOC'] }] }
  }));
  const loaded = loadUsedPriceReferences(file);
  assert.deepEqual(loaded.meta, { rows: 1, used: 1, noDate: 0, belowMinimum: 0, scopeItems: 1, generatedAt: '2026-12-22T00:00:00.000Z' });
  assert.equal(loaded.skuOf('微星 MSI GeForce RTX 5060 8G VENTUS 2X OC 二手', 'gpu'), 'msi rtx5060 8g ventus 2x oc');
  assert.equal(loaded.skuOf('MSI RTX 5060 GAMING TRIO', 'gpu'), null);
  assert.equal(loadUsedPriceReferences(path.join(directory, 'none.json')).references, null);
  fs.writeFileSync(path.join(directory, 'broken.json'), '{');
  assert.match(loadUsedPriceReferences(path.join(directory, 'broken.json')).meta.reason, /^unreadable/);
});

test('an existing history table gains the archive columns; its old rows stay but never enter the statistics', async () => {
  await exec(process.env.DB_PATH, `CREATE TABLE used_price_history (id INTEGER PRIMARY KEY AUTOINCREMENT, keyword TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general', platform TEXT NOT NULL, product_name TEXT NOT NULL, price_ntd INTEGER NOT NULL,
    is_sold INTEGER NOT NULL DEFAULT 0, sales_count INTEGER NOT NULL DEFAULT 0, url TEXT NOT NULL DEFAULT '', recorded_at TEXT NOT NULL);
    INSERT INTO used_price_history (keyword, platform, product_name, price_ntd, recorded_at) VALUES ('RTX 4060', '露天', '【今日下殺】適用於 rtx4060', 50466, '2026-12-14T00:00:00Z');`);
  await db.initDatabase();
  const columns = (await db.runQuery('PRAGMA table_info(used_price_history)')).map(column => column.name);
  for (const name of ['identity', 'model_key', 'sku', 'keywords', 'sale_state', 'price_judged', 'status', 'first_seen', 'last_seen']) assert.ok(columns.includes(name), name);
  assert.equal((await db.runQuery('SELECT COUNT(*) n FROM used_price_history'))[0].n, 1);
  // The collaborator's writer still works; such rows carry no identity.
  assert.equal(await db.saveUsedPriceHistoryBatch([{ keyword: 'RTX 4060', platform: '露天', productName: '舊規則資料', priceNtd: 23000 }]), 1);
  assert.deepEqual(await db.getUsedAndSoldMarketSummary(), { usedSummary: [], soldSummary: [], latestRecordedAt: null });
  assert.equal((await db.getUsedPriceHistoryByKeyword('rtx 4060')).length, 2);
});

test('records keep one row per listing; changes are events; review retires the price; refusals are not observations', async () => {
  const t = day => `2026-12-${String(day).padStart(2, '0')}T00:00:00.000Z`;
  assert.deepEqual(await db.recordUsedPriceObservations([seen('I5 13600K 拆機', 5600)], t(1)), { inserted: 1, changed: 0, touched: 0, stale: 0, skipped: 0 });
  // Two searches finding it at once: still one row.
  await Promise.all([db.recordUsedPriceObservations([seen('I5 13600K 拆機', 5600)], t(2)), db.recordUsedPriceObservations([seen('I5 13600K 拆機', 5600)], t(2))]);
  assert.equal((await db.recordUsedPriceObservations([seen('I5 13600K 拆機', 5300)], t(3))).changed, 1);
  assert.equal((await db.recordUsedPriceObservations([seen('I5 13600K 拆機', 9999)], t(2))).stale, 1);
  const rows = await db.runQuery('SELECT * FROM used_price_history WHERE identity IS NOT NULL');
  assert.equal(rows.length, 1);
  assert.equal(rows[0].price_ntd, 5300);
  assert.equal(rows[0].model_key, 'i513600k');
  assert.equal(rows[0].category, 'cpu');
  assert.equal(rows[0].price_judged, 1);
  const { usedSummary, latestRecordedAt } = await db.getUsedAndSoldMarketSummary();
  assert.deepEqual(usedSummary.map(({ keyword, category, model_key, is_sold, sample_count, min_ntd, avg_ntd, max_ntd, unjudged_count }) =>
    ({ keyword, category, model_key, is_sold, sample_count, min_ntd, avg_ntd, max_ntd, unjudged_count })),
  [{ keyword: 'i5-13600K', category: 'cpu', model_key: 'i513600k', is_sold: 0, sample_count: 1, min_ntd: 5300, avg_ntd: 5300, max_ntd: 5300, unjudged_count: 0 }]);
  assert.equal(latestRecordedAt, t(3));

  // A refusal (here a new item) says nothing about the stored listing.
  assert.equal((await db.recordUsedPriceObservations([seen('I5 13600K 全新未拆', 5300)], t(4))).changed, 0);
  // Far from the earlier sales: the listing goes to review and its old price stops counting.
  const far = seen('I5 13600K 拆機', 20000);
  assert.equal(far.decision, 'pending');
  assert.equal((await db.recordUsedPriceObservations([far], t(5))).changed, 1);
  assert.deepEqual((await db.getUsedAndSoldMarketSummary()).usedSummary, []);
  const events = await db.runQuery('SELECT status, price_ntd, reason FROM used_price_events ORDER BY observed_at');
  assert.deepEqual(events.map(event => [event.status, event.price_ntd]), [['stored', 5600], ['stored', 5300], ['pending', null]]);
  assert.match(events[2].reason, /已售中位 5500/);
});

test('the same CPU at the same price on two sites counts once in the statistics', async () => {
  const at = '2026-12-10T00:00:00.000Z';
  const listing = (platform, url) => judgeListing({ platform, name: 'Intel i5-13600K 二手 拆機', price: '5400', url }, 'i5-13600K', { references, observedAt: at });
  await db.recordUsedPriceObservations([
    listing('旋轉拍賣', 'https://tw.carousell.com/p/i5-13600k-1490000001/'),
    listing('Yahoo 拍賣', 'https://tw.bid.yahoo.com/item/101790000001')
  ], at);
  assert.equal((await db.runQuery("SELECT COUNT(*) n FROM used_price_history WHERE status = 'stored' AND model_key = 'i513600k'"))[0].n, 2);
  const [row] = (await db.getUsedAndSoldMarketSummary()).usedSummary;
  assert.equal(row.sample_count, 1);
  assert.equal(row.avg_ntd, 5400);
});
