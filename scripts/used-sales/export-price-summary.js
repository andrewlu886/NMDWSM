// Writes data/used-sales-price-summary.json: the median sold price of each CPU/GPU model with at least
// three sales. The website reads it for the precise-search price check (src/services/price-reference.js);
// the sold database itself stays on this computer.
const fs = require('node:fs');
const path = require('node:path');
const store = require('./db');
const policy = require('../../public/market-search-policy');

const SUMMARY = path.resolve(__dirname, '../../data/used-sales-price-summary.json');
const MINIMUM_SALES = 3;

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
  const summary = { generatedAt: new Date().toISOString(), minimumSales: MINIMUM_SALES, models };
  const temporary = `${SUMMARY}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, `${JSON.stringify(summary, null, 1)}\n`);
  fs.renameSync(temporary, SUMMARY);
  return { path: SUMMARY, models: Object.keys(models).length };
}

if (require.main === module) {
  (async () => {
    const db = store.open();
    try { console.log(JSON.stringify(await exportPriceSummary(db))); }
    finally { await db.close(); }
  })().catch(error => { console.error(error); process.exitCode = 1; });
}

module.exports = { exportPriceSummary };
