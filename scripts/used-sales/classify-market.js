// Add separate sold and available views to Claude's used-sales database.
const store = require('./db');
const { buildScope, matchScope } = require('./ptt-scope');
const { sha256 } = require('./store-listing');
const { isBundle } = require('./parse-ptt');

const CUTOFF = '2024-12-31T16:00:00.000Z'; // Midnight 2025-01-01 in Taiwan.
const CATEGORIES = new Set(['cpu', 'motherboard', 'ram', 'gpu']);
const NEW = /(?:全新未|全新品|未拆封|未曾使用|^全新$|^new(?: \(title\))?$)/i;
const PRICE_SCOPES = new Set(['unit', 'kit']);

const dbFields = {
  '來源': 'l.source_id', '網址': 'l.url', '標題': 'l.title', '刊登時間': 'l.posted_at',
  '售出狀態': 'c.status', '標記售出時間': 'l.sold_marked_at', '售出時間精確度': 'l.sold_time_precision',
  '型號原文': 'i.model_text', '數量': 'i.quantity_listed', '價格範圍': 'i.price_scope',
  '首次觀測價': 'i.first_observed_price', '最後公開價': 'i.last_listed_price', '確認成交價': 'i.confirmed_sale_price',
  '價格種類': 'i.price_kind', '品況原文': 'i.condition_text', '保固原文': 'i.warranty_text',
  '購買日期原文': 'i.purchase_date_text', '購入價': 'i.purchase_price', '運費交易方式': 'i.shipping_note',
  '可用於校正': 'i.calibration_eligible', '排除原因': 'i.exclude_reason', '待人工審核': 'i.needs_review',
  '同商品群組': 'l.listing_group_id', '首次觀測時間': 'l.first_observed_at', '最後觀測時間': 'l.last_observed_at',
  '類別': 'i.category', '對應型號': 'c.canonical', '狀態證據': 'c.evidence',
  '原文證據': 'i.evidence_text', '分類原因': 'c.reason'
};
const projection = Object.entries(dbFields).map(([label, sql]) => sql + ' AS "' + label + '"').join(', ');
const archivedFields = Object.keys(dbFields).map(label => "json_extract(snapshot, '$." + label + "') AS \"" + label + '"').join(', ');
const current = 'FROM used_sales_classification c JOIN used_sale_items i ON i.id=c.item_id JOIN used_listings l ON l.id=i.listing_id';
const SOLD_VIEW = 'CREATE VIEW used_sales_sold AS SELECT ' + archivedFields +
  ' FROM (SELECT snapshot, ROW_NUMBER() OVER (PARTITION BY source_id,article_id,item_no,scope_key ORDER BY observed_at DESC,fingerprint DESC) AS revision ' +
  'FROM used_sales_sold_archive WHERE scope_review_reason IS NULL)' +
  ' WHERE revision=1 ORDER BY "刊登時間" DESC,"來源","網址";';
const SCHEMA = "CREATE TABLE IF NOT EXISTS used_sales_classification " +
  "(item_id INTEGER PRIMARY KEY REFERENCES used_sale_items(id) ON DELETE CASCADE, scope_key TEXT, canonical TEXT, " +
  "status TEXT NOT NULL, reason TEXT, evidence TEXT);" +
  "CREATE TABLE IF NOT EXISTS used_sales_sold_archive " +
  "(source_id TEXT NOT NULL, article_id TEXT NOT NULL, item_no INTEGER NOT NULL, scope_key TEXT NOT NULL, " +
  "fingerprint TEXT NOT NULL, snapshot TEXT NOT NULL, observed_at TEXT NOT NULL, scope_review_reason TEXT, " +
  "PRIMARY KEY(source_id,article_id,item_no,scope_key,fingerprint));" +
  'CREATE VIEW IF NOT EXISTS used_sales_active AS SELECT ' + projection + ' ' + current +
  " WHERE c.status='for_sale' ORDER BY l.posted_at DESC,l.id DESC,i.item_no;" +
  'CREATE VIEW IF NOT EXISTS used_sales_review AS SELECT ' + projection + ' ' + current +
  " WHERE c.status NOT IN ('sold','for_sale','excluded') ORDER BY l.posted_at DESC;" +
  'CREATE VIEW IF NOT EXISTS used_sales_all_classified AS SELECT ' + projection + ' ' + current + ' ORDER BY l.posted_at DESC;';

function classify(row, scope) {
  let match = null;
  let status = 'excluded';
  let reason;
  const evidence = row.item_evidence || row.sale_status_evidence;
  const sourceStatus = row.item_status || row.sale_status;
  if (!CATEGORIES.has(row.category)) {
    reason = '類別不在指定範圍';
  } else {
    const result = matchScope(row.model_text, scope, row.category);
    match = result.level === 'exact_alias' ? result.matches[0] : null;
    if (row.scope_key && match?.key !== row.scope_key) match = null;
    const condition = String(row.condition_text || '').replace(/非全新|幾乎全新|近全新|非未拆封/g, '');
    if (row.posted_at && Date.parse(row.posted_at) < Date.parse(CUTOFF)) reason = '早於 2025-01-01';
    else if (NEW.test(condition) || /(?:^|_)new(?:_|$)|not_marked_used/.test(row.exclude_reason || '')) reason = '全新或未確認二手';
    else if (!match) { status = 'review'; reason = '未能唯一對應圖片資料夾型號'; }
    else if (!row.posted_at || !Number.isFinite(Date.parse(row.posted_at))) { status = 'review'; reason = '缺少可核對的刊登日期'; }
    else if (row.exclude_reason || row.needs_review || !PRICE_SCOPES.has(row.price_scope) ||
      isBundle(row.model_text, '', '', row.category) || !(row.last_listed_price > 0 || row.confirmed_sale_price > 0)) {
      status = 'review'; reason = row.exclude_reason || '品項價格需核對';
    } else if (sourceStatus === 'sold') {
      status = 'sold';
    } else if (sourceStatus === 'for_sale' && row.collection_state === 'tracking' &&
      (row.source_id !== 'yahoo' || row.sale_status_evidence === 'platform_stock_verified') &&
      Date.now() - Date.parse(row.last_observed_at) < 30 * 86400000) {
      status = 'for_sale';
    } else {
      status = 'review';
      reason = sourceStatus === 'for_sale' ? '目前販售狀態待複查' : '狀態為 ' + sourceStatus;
    }
  }
  return { match, status, reason: reason || null, evidence };
}

async function refreshSoldArchiveScope(db, scope) {
  const archived = await db.all('SELECT rowid,scope_key,snapshot,scope_review_reason FROM used_sales_sold_archive');
  for (const row of archived) {
    const item = JSON.parse(row.snapshot);
    const match = matchScope(item['型號原文'], scope, item['類別']);
    const candidate = match.level === 'exact_alias' ? match.matches[0] : null;
    const reason = candidate?.key === row.scope_key && candidate?.canonical === item['對應型號']
      ? null
      : '存檔型號無法唯一核對至目前的圖片資料夾';
    if (row.scope_review_reason !== reason) {
      await db.run('UPDATE used_sales_sold_archive SET scope_review_reason=? WHERE rowid=?', [reason, row.rowid]);
    }
  }
}

async function classifyMarket() {
  const scope = buildScope();
  const db = store.open();
  try {
    await db.exec('PRAGMA foreign_keys=ON; PRAGMA busy_timeout=20000;');
    await db.exec(SCHEMA);
    const ptt = (await db.all('PRAGMA table_info(used_ptt_item_matches)')).some(column => column.name === 'item_status');
    const rows = await db.all('SELECT i.*,l.source_id,l.posted_at,l.sale_status,l.sale_status_evidence,l.collection_state,l.last_observed_at,' +
      (ptt ? 'p.scope_key,p.item_status,p.sold_evidence AS item_evidence' : 'NULL AS scope_key,NULL AS item_status,NULL AS item_evidence') +
      ' FROM used_sale_items i JOIN used_listings l ON l.id=i.listing_id' +
      (ptt ? ' LEFT JOIN used_ptt_item_matches p ON p.item_id=i.id' : ''));
    const classified = rows.map(row => ({ row, ...classify(row, scope) }));
    await db.exec('BEGIN IMMEDIATE');
    try {
      const columns = await db.all('PRAGMA table_info(used_sales_sold_archive)');
      if (!columns.some(column => column.name === 'scope_review_reason')) {
        await db.exec('ALTER TABLE used_sales_sold_archive ADD COLUMN scope_review_reason TEXT');
      }
      for (const { row, match, status, reason, evidence } of classified) {
        await db.run('INSERT OR REPLACE INTO used_sales_classification SELECT ?,?,?,?,?,? WHERE EXISTS (SELECT 1 FROM used_sale_items WHERE id=?)',
          [row.id, match?.key || null, match?.canonical || null, status, reason, evidence, row.id]);
      }
      const sold = await db.all('SELECT l.source_id,l.source_listing_id,i.item_no,c.scope_key,' + projection + ' ' + current + " WHERE c.status='sold'");
      for (const { source_id, source_listing_id, item_no, scope_key, ...fields } of sold) {
        // Preserve earlier changes to price and evidence, even if the public post disappears.
        const snapshot = JSON.stringify(fields);
        const version = { ...fields };
        delete version['最後觀測時間'];
        await db.run('INSERT OR IGNORE INTO used_sales_sold_archive (source_id,article_id,item_no,scope_key,fingerprint,snapshot,observed_at) VALUES (?,?,?,?,?,?,?)',
          [source_id, source_listing_id, item_no, scope_key, sha256(JSON.stringify(version)), snapshot, fields['最後觀測時間']]);
      }
      await refreshSoldArchiveScope(db, scope);
      const view = await db.get("SELECT sql FROM sqlite_master WHERE type='view' AND name='used_sales_sold'");
      if (!view?.sql.includes('scope_review_reason IS NULL')) {
        await db.exec('DROP VIEW IF EXISTS used_sales_sold; ' + SOLD_VIEW);
      }
      await db.exec('COMMIT');
    } catch (error) { await db.exec('ROLLBACK'); throw error; }
    const report = await db.all("SELECT 來源,類別,'已售出' AS 分類,COUNT(*) AS 筆數 FROM used_sales_sold GROUP BY 來源,類別 UNION ALL SELECT 來源,類別,'販售中',COUNT(*) FROM used_sales_active GROUP BY 來源,類別 ORDER BY 來源,類別,分類");
    return { database: db.path, scope: scope.sha256, classified: rows.length, report,
      review: await db.get('SELECT COUNT(*) AS n FROM used_sales_review'),
      archived: await db.get('SELECT COUNT(*) AS versions,COUNT(scope_review_reason) AS heldForScopeReview FROM used_sales_sold_archive') };
  } finally {
    await db.close();
  }
}

if (require.main === module) classifyMarket().then(report => console.log(JSON.stringify(report, null, 2)))
  .catch(error => { console.error(error.message); process.exitCode = 1; });

module.exports = { classifyMarket };
