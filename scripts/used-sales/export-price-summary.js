// Writes data/used-sales-price-summary.json: the median sold price of each CPU/GPU model with at least
// three sales. The website reads it for the precise-search price check (src/services/price-reference.js);
// the sold database itself stays on this computer. It also writes data/used-sales-references.json: every verified
// CPU, GPU and motherboard sale with its date, and the GPU/motherboard model list, for the used price archive
// (src/services/used-price-references.js), which judges a price only by earlier sales of the same SKU.
const fs = require('node:fs');
const path = require('node:path');
const store = require('./db');
const policy = require('../../public/market-search-policy');
const { buildScope } = require('./ptt-scope');

const SUMMARY = path.resolve(__dirname, '../../data/used-sales-price-summary.json');
const REFERENCES = path.resolve(__dirname, '../../data/used-sales-references.json');
const MINIMUM_SALES = 3;

const writeJson = (destination, data) => {
  const temporary = `${destination}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, `${JSON.stringify(data, null, 1)}\n`);
  fs.renameSync(temporary, destination);
};

async function exportReferences(db, destination = REFERENCES) {
  const rows = await db.all(`SELECT i.category, c.canonical, i.last_listed_price price, l.posted_at postedAt, l.url,
    COALESCE(l.listing_group_id, l.source_id || ':' || l.source_listing_id) entity
    FROM used_sales_classification c JOIN used_sale_items i ON i.id = c.item_id JOIN used_listings l ON l.id = i.listing_id
    WHERE c.status = 'sold' AND i.last_listed_price > 0 AND i.category IN ('cpu', 'gpu', 'motherboard')
    ORDER BY l.posted_at, l.url, c.canonical`);
  // The model list comes from the image folders on this computer; without them the previous list is kept.
  let items;
  try {
    items = buildScope().items.filter(item => item.category === 'gpu' || item.category === 'motherboard')
      .map(({ key, category, canonical, aliases, aliasGuards }) => ({ key, category, canonical, aliases, ...(aliasGuards && { aliasGuards }) }));
  } catch {
    try { items = JSON.parse(fs.readFileSync(destination, 'utf8')).scope?.items || []; } catch { items = []; }
  }
  writeJson(destination, { generatedAt: new Date().toISOString(), rows, scope: { items } });
  return { path: destination, rows: rows.length, scopeItems: items.length };
}

async function exportPriceSummary(db) {
  const rows = await db.all(`SELECT c.canonical, i.last_listed_price price FROM used_sales_classification c
    JOIN used_sale_items i ON i.id = c.item_id WHERE c.status = 'sold' AND i.last_listed_price > 0`);
  const byModel = new Map();
  for (const row of rows) {
    const model = policy.models(row.canonical)[0]?.model;
    if (model) byModel.set(model, [...(byModel.get(model) || []), row.price]);
  }
  const models = {};
  for (const [model, prices] of [...byModel].sort(([a], [b]) => a.localeCompare(b))) {
    if (prices.length < MINIMUM_SALES) continue;
    const sorted = [...prices].sort((a, b) => a - b);
    const middle = Math.floor(sorted.length / 2);
    const median = sorted.length % 2 ? sorted[middle] : Math.round((sorted[middle - 1] + sorted[middle]) / 2);
    models[model] = { median, count: sorted.length };
  }
  writeJson(SUMMARY, { generatedAt: new Date().toISOString(), minimumSales: MINIMUM_SALES, models });
  return { path: SUMMARY, models: Object.keys(models).length, references: await exportReferences(db) };
}

if (require.main === module) {
  (async () => {
    const db = store.open();
    try { console.log(JSON.stringify(await exportPriceSummary(db))); }
    finally { await db.close(); }
  })().catch(error => { console.error(error); process.exitCode = 1; });
}

module.exports = { exportPriceSummary, exportReferences };
