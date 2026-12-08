// Summary of data/used-sales.db and CSV exports of verified sales (no network).
// --export adds CSV files to the report. --export-only refreshes CSV files without regrouping records.
const fs = require('fs');
const path = require('path');
const store = require('./db');

const EXPORTS = path.join(__dirname, '..', '..', '.cache', 'used-sales', 'exports');
const csv = value => value == null ? '' : /[",\r\n]/.test(String(value)) ? `"${String(value).replace(/"/g, '""')}"` : String(value);

async function exportSold(db) {
  fs.mkdirSync(EXPORTS, { recursive: true });
  const header = (await db.all('PRAGMA table_info(used_sales_sold)')).map(column => column.name);
  if (!header.length) throw new Error('Missing used_sales_sold view');
  const counts = {};
  for (const category of ['cpu', 'gpu', 'ram', 'motherboard']) {
    const rows = await db.all('SELECT * FROM used_sales_sold WHERE "類別" = ?', [category]);
    const destination = path.join(EXPORTS, `used_sales_${category}.csv`);
    const temporary = `${destination}.${process.pid}.tmp`;
    // UTF-8 BOM so Excel opens the Chinese headers correctly.
    fs.writeFileSync(temporary,
      `﻿${[header, ...rows.map(row => header.map(column => row[column]))].map(line => line.map(csv).join(',')).join('\n')}\n`, { flag: 'wx' });
    fs.renameSync(temporary, destination);
    counts[category] = rows.length;
  }
  return counts;
}

// Reposts: same seller (hash) and same first-item model text after normalisation within one source.
async function groupReposts(db) {
  const rows = await db.all(`SELECT l.id, l.source_id, l.seller_hash, l.posted_at, i.model_text FROM used_listings l
    JOIN used_sale_items i ON i.listing_id = l.id AND i.item_no = 1 WHERE l.seller_hash IS NOT NULL ORDER BY l.posted_at`);
  const norm = text => String(text).normalize('NFKC').toUpperCase().replace(/[^A-Z0-9]/g, '');
  const groups = new Map();
  for (const row of rows) {
    const keyText = `${row.source_id}|${row.seller_hash}|${norm(row.model_text)}`;
    if (!groups.has(keyText)) groups.set(keyText, `g${row.id}`);
    await db.run('UPDATE used_listings SET listing_group_id = ? WHERE id = ?', [groups.get(keyText), row.id]);
  }
  // Sources without a seller name (Mobile01 list pages) group only by their own listing id.
  await db.run(`UPDATE used_listings SET listing_group_id = 'g' || id WHERE listing_group_id IS NULL`);
}

async function main() {
  if (process.argv.includes('--export-only')) {
    const db = store.open();
    try { console.log(JSON.stringify(await exportSold(db))); }
    finally { await db.close(); }
    return;
  }
  const db = await store.init();
  await groupReposts(db);
  const bySource = await db.all(`SELECT source_id, COUNT(*) listings, SUM(sale_status = 'sold') sold, SUM(sale_status = 'for_sale') for_sale,
    SUM(sale_status NOT IN ('sold', 'for_sale')) other_status, SUM(parse_status = 'needs_review') needs_review,
    SUM(parse_status = 'not_a_sale') not_a_sale, COUNT(DISTINCT listing_group_id) independent_groups, MIN(posted_at) earliest, MAX(posted_at) latest
    FROM used_listings GROUP BY source_id`);
  const byCategory = await db.all(`SELECT i.category, l.source_id, COUNT(*) items, SUM(l.sale_status = 'sold') sold, SUM(l.sale_status = 'for_sale') for_sale,
    SUM(i.first_observed_price IS NOT NULL AND i.price_scope IN ('unit', 'kit')) priced, SUM(i.confirmed_sale_price IS NOT NULL) confirmed_price,
    SUM(i.price_scope = 'lot_total') lot_total, SUM(i.calibration_eligible) eligible, SUM(i.needs_review) needs_review,
    COUNT(DISTINCT l.listing_group_id) independent_groups,
    ROUND(100.0 * SUM(i.purchase_date IS NULL) / COUNT(*), 1) purchase_date_missing_pct,
    ROUND(100.0 * SUM(i.condition_text IS NULL) / COUNT(*), 1) condition_missing_pct,
    ROUND(100.0 * SUM(i.warranty_text IS NULL) / COUNT(*), 1) warranty_missing_pct
    FROM used_sale_items i JOIN used_listings l ON l.id = i.listing_id
    WHERE i.category IN ('cpu', 'gpu', 'ram', 'motherboard') GROUP BY i.category, l.source_id ORDER BY i.category, l.source_id`);
  const excluded = await db.all(`SELECT COALESCE(exclude_reason, '(none)') reason, COUNT(*) n FROM used_sale_items GROUP BY 1 ORDER BY n DESC`);
  const priceKinds = await db.all(`SELECT price_kind, COUNT(*) n FROM used_sale_items WHERE category IN ('cpu','gpu','ram','motherboard') GROUP BY 1`);
  if (process.argv.includes('--export')) await exportSold(db);
  console.log(JSON.stringify({ db: db.path, bySource, byCategory, priceKinds, excluded }, null, 1));
  await db.close();
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });

module.exports = { exportSold };
