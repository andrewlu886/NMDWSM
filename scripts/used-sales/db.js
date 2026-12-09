// Local database for used CPU/GPU/RAM/motherboard listings (data/used-sales.db, ignored by git, never deployed).
// One row per source listing, append-only observations of it, and one row per priced item it offers.
// Unknown values stay NULL: nothing here is guessed, and a listed price is never stored as a confirmed sale price.
const sqlite3 = require('sqlite3');
const fs = require('fs');
const path = require('path');

const DB_PATH = process.env.USED_SALES_DB || path.join(__dirname, '..', '..', 'data', 'used-sales.db');

const SCHEMA = `
CREATE TABLE IF NOT EXISTS used_sources (
  id TEXT PRIMARY KEY,                 -- 'coolaler'
  name TEXT NOT NULL,
  base_url TEXT NOT NULL,
  robots_checked_at TEXT,
  robots_sha256 TEXT,
  enabled INTEGER NOT NULL DEFAULT 1,
  disabled_reason TEXT
);

CREATE TABLE IF NOT EXISTS used_crawl_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id TEXT NOT NULL REFERENCES used_sources(id),
  mode TEXT NOT NULL,                  -- 'trial' / 'backfill' / 'incremental'
  started_at TEXT NOT NULL,
  finished_at TEXT,
  status TEXT NOT NULL DEFAULT 'running', -- running / finished / stopped / failed
  stop_reason TEXT,
  cursor TEXT,                         -- resume point (JSON)
  requests INTEGER NOT NULL DEFAULT 0,
  parser_version TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS used_listings (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id TEXT NOT NULL REFERENCES used_sources(id),
  source_listing_id TEXT NOT NULL,     -- thread id on the source
  url TEXT NOT NULL,
  title TEXT,
  seller_hash TEXT,                    -- HMAC of the public author name; does not prove identity across sites
  region TEXT,
  posted_at TEXT,                      -- first post time shown by the source
  first_observed_at TEXT NOT NULL,
  last_observed_at TEXT NOT NULL,
  sale_status TEXT NOT NULL DEFAULT 'unknown', -- for_sale / sold / reserved / withdrawn / unknown (last confirmed)
  sale_status_evidence TEXT,           -- e.g. 'title_prefix', 'seller_post'
  sold_marked_at TEXT,                 -- time of the seller post that marked it sold, if any
  sold_time_precision TEXT,            -- seller_post_time / title_only / unknown
  collection_state TEXT NOT NULL DEFAULT 'tracking', -- tracking / stopped
  stopped_at TEXT,
  listing_group_id TEXT,               -- reposts of the same goods share a group
  parse_status TEXT NOT NULL DEFAULT 'parsed', -- parsed / needs_review / not_a_sale
  parse_note TEXT,
  parser_version TEXT NOT NULL,
  UNIQUE(source_id, source_listing_id)
);

CREATE TABLE IF NOT EXISTS used_listing_observations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL REFERENCES used_listings(id) ON DELETE CASCADE,
  observed_at TEXT NOT NULL,
  run_id INTEGER REFERENCES used_crawl_runs(id),
  title TEXT,
  sale_status TEXT NOT NULL,
  post_count INTEGER,
  content_sha256 TEXT NOT NULL,        -- hash of the fetched page; it cannot rebuild the page
  parser_version TEXT NOT NULL
);

-- Every price the seller stated, in post order: the first offer, later drops, the sold note.
CREATE TABLE IF NOT EXISTS used_price_events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL REFERENCES used_listings(id) ON DELETE CASCADE,
  post_index INTEGER NOT NULL,
  posted_at TEXT,
  by_seller INTEGER,                   -- 1 when the post author is the listing author
  event_kind TEXT NOT NULL,            -- listed / price_drop / sold_note / reserved_note / other
  amount INTEGER,                      -- TWD, NULL when the post carries no single amount
  evidence_text TEXT NOT NULL,         -- short excerpt the amount came from, contact details removed
  UNIQUE(listing_id, post_index, event_kind)
);

CREATE TABLE IF NOT EXISTS used_sale_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  listing_id INTEGER NOT NULL REFERENCES used_listings(id) ON DELETE CASCADE,
  item_no INTEGER NOT NULL,            -- order within the first post
  category TEXT,                       -- cpu / gpu / ram / motherboard / other / NULL when unclear
  model_text TEXT NOT NULL,            -- as written by the seller
  quantity_listed INTEGER,
  price_scope TEXT NOT NULL,           -- unit / kit / lot_total / unknown
  first_observed_price INTEGER,        -- first single amount seen for this item (not a proven initial price)
  last_listed_price INTEGER,           -- last single amount the seller stated before the listing closed
  confirmed_sale_price INTEGER,        -- only when the seller states the amount it actually sold for
  price_kind TEXT NOT NULL,            -- listed / listed_negotiable / none
  negotiable INTEGER,
  shipping_note TEXT,
  condition_text TEXT,
  warranty_text TEXT,
  purchase_date_text TEXT,             -- as written (e.g. '113/10購入'); not converted when ambiguous
  purchase_date TEXT,                  -- ISO date only when the text states it unambiguously
  purchase_date_precision TEXT,        -- day / month / year / NULL
  purchase_price INTEGER,              -- only when stated by the seller
  calibration_eligible INTEGER NOT NULL DEFAULT 0,
  exclude_reason TEXT,                 -- e.g. 'bundle_total_only', 'not_target_category'
  needs_review INTEGER NOT NULL DEFAULT 0,
  evidence_text TEXT NOT NULL,
  parser_version TEXT NOT NULL,
  UNIQUE(listing_id, item_no)
);

CREATE TABLE IF NOT EXISTS used_column_notes (
  table_name TEXT NOT NULL,
  column_name TEXT NOT NULL,
  note TEXT NOT NULL,
  PRIMARY KEY (table_name, column_name)
);

CREATE INDEX IF NOT EXISTS idx_used_items_category ON used_sale_items(category);
CREATE INDEX IF NOT EXISTS idx_used_listings_status ON used_listings(sale_status, collection_state);
`;

// Chinese views for collaborators opening the file in DB Browser: one page per category.
const VIEW_COLUMNS = `
  l.source_id AS 來源, l.url AS 網址, l.title AS 標題, l.posted_at AS 刊登時間,
  l.sale_status AS 售出狀態, l.sold_marked_at AS 標記售出時間, l.sold_time_precision AS 售出時間精確度,
  i.model_text AS 型號原文, i.quantity_listed AS 數量, i.price_scope AS 價格範圍,
  i.first_observed_price AS 首次觀測價, i.last_listed_price AS 最後公開價, i.confirmed_sale_price AS 確認成交價,
  i.price_kind AS 價格種類, i.condition_text AS 品況原文, i.warranty_text AS 保固原文,
  i.purchase_date_text AS 購買日期原文, i.purchase_price AS 購入價, i.shipping_note AS 運費交易方式,
  i.calibration_eligible AS 可用於校正, i.exclude_reason AS 排除原因, i.needs_review AS 待人工審核,
  l.listing_group_id AS 同商品群組, l.first_observed_at AS 首次觀測時間, l.last_observed_at AS 最後觀測時間`;
const VIEWS = ['cpu', 'gpu', 'ram', 'motherboard'].map(category => `
DROP VIEW IF EXISTS used_sales_${category};
CREATE VIEW used_sales_${category} AS
  SELECT ${VIEW_COLUMNS}
  FROM used_sale_items i JOIN used_listings l ON l.id = i.listing_id
  WHERE i.category = '${category}'
  ORDER BY l.posted_at DESC;`).join('\n');

const COLUMN_NOTES = [
  ['used_sale_items', 'first_observed_price', '本程式第一次看到的單一價格；回填舊文時不等於原始刊登價'],
  ['used_sale_items', 'last_listed_price', '賣家在結案前最後公開的單一價格；已售出時也只是標價，不是成交價'],
  ['used_sale_items', 'confirmed_sale_price', '只有賣家明寫「以 X 元售出」時才填，其餘為空'],
  ['used_sale_items', 'price_scope', 'unit=單件價、kit=套組價（如 2x16GB）、lot_total=多件合售總價（不進統計）'],
  ['used_sale_items', 'calibration_eligible', '1=單件、有價格、類別明確；只代表可進一步審核，不代表已驗證'],
  ['used_listings', 'seller_hash', '公開作者名的 HMAC；不能證明跨站是同一人'],
  ['used_listings', 'sale_status', '最後確認的狀態；停止追蹤不等於售出'],
  ['used_price_events', 'evidence_text', '價格出處的短摘錄，已移除電話、LINE 等聯絡方式']
];

function open() {
  fs.mkdirSync(path.dirname(DB_PATH), { recursive: true });
  const db = new sqlite3.Database(DB_PATH);
  const run = (sql, params = []) => new Promise((resolve, reject) =>
    db.run(sql, params, function done(error) { error ? reject(error) : resolve(this); }));
  const get = (sql, params = []) => new Promise((resolve, reject) =>
    db.get(sql, params, (error, row) => error ? reject(error) : resolve(row)));
  const all = (sql, params = []) => new Promise((resolve, reject) =>
    db.all(sql, params, (error, rows) => error ? reject(error) : resolve(rows)));
  const exec = sql => new Promise((resolve, reject) => db.exec(sql, error => error ? reject(error) : resolve()));
  const close = () => new Promise(resolve => db.close(() => resolve()));
  return { db, run, get, all, exec, close, path: DB_PATH };
}

async function init({ busyTimeout } = {}) {
  const store = open();
  if (busyTimeout !== undefined) store.db.configure('busyTimeout', busyTimeout);
  await store.exec('PRAGMA foreign_keys = ON; PRAGMA journal_mode = WAL;');
  await store.exec(SCHEMA);
  await store.exec(VIEWS);
  for (const note of COLUMN_NOTES) {
    await store.run('INSERT OR REPLACE INTO used_column_notes (table_name, column_name, note) VALUES (?, ?, ?)', note);
  }
  return store;
}

module.exports = { DB_PATH, init, open };
