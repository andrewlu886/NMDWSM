#!/usr/bin/env node
// 專用於將「經人工審核確認」的 Facebook 社團已售出紀錄，依既有資料紀律寫入 data/used-sales.db，
// 並選擇性串接 classify-market -> exportSold -> exportPriceSummary -> sync-to-valuation-deals 全鏈路。
//
// 嚴格規則：
// - 時間範圍：posted_at >= 2025-01-01（台灣時間）
// - 不可猜測型號：必須透過 ptt-scope.js 的 matchScope 取得唯一 exact_alias
// - 不可將合售總價拆分估算：price_scope 僅接受 'unit' 或 'kit'
// - 不可將標價誤記為確認成交價：confirmed_sale_price 僅在 price_kind === 'confirmed' 時寫入
// - 必須具備明確已售出證據（sale_status_evidence）
//
// 使用方式：
//   node scripts/used-sales/import-fb-reviewed.js --input <json檔> [--dry-run] [--skip-sync]

const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const store = require('./db');
const { buildScope, matchScope } = require('./ptt-scope');
const { classifyMarket } = require('./classify-market');
const { exportSold } = require('./report');
const { exportPriceSummary } = require('./export-price-summary');
const { syncUsedSalesToValuationDeals } = require('./sync-to-valuation-deals');

const PARSER_VERSION = 'fb-reviewed-v1';
const CUTOFF_MS = Date.parse('2024-12-31T16:00:00.000Z'); // 2025-01-01 00:00:00+08:00
const ALLOWED_CATEGORIES = new Set(['cpu', 'gpu', 'motherboard', 'ram']);
const ALLOWED_PRICE_SCOPES = new Set(['unit', 'kit']);
const NEW_ITEM_RE = /(?:全新未|全新品|未拆封|未曾使用|^全新$)/i;

const FB_GROUPS = {
  'fb-group-1923977991158636': {
    id: 'fb-group-1923977991158636',
    slug: '1923977991158636',
    name: 'Facebook 社團 1923977991158636',
    baseUrl: 'https://www.facebook.com/groups/1923977991158636'
  },
  'fb-group-547598856155394': {
    id: 'fb-group-547598856155394',
    slug: '547598856155394',
    name: 'Facebook 社團 547598856155394',
    baseUrl: 'https://www.facebook.com/groups/547598856155394'
  },
  'fb-group-507315352749401': {
    id: 'fb-group-507315352749401',
    slug: '507315352749401',
    name: 'Facebook 社團 507315352749401',
    baseUrl: 'https://www.facebook.com/groups/507315352749401'
  },
  'fb-group-172473740077344': {
    id: 'fb-group-172473740077344',
    slug: '172473740077344',
    name: 'Facebook 社團 172473740077344',
    baseUrl: 'https://www.facebook.com/groups/172473740077344'
  },
  'fb-group-IUCBBS': {
    id: 'fb-group-IUCBBS',
    slug: 'IUCBBS',
    name: 'Facebook 社團 IUCBBS',
    baseUrl: 'https://www.facebook.com/groups/IUCBBS'
  }
};

function resolveGroupSource(record) {
  const raw = String(record.source_id || record.group || record.url || '').trim();
  for (const group of Object.values(FB_GROUPS)) {
    if (
      raw === group.id ||
      raw.toLowerCase() === group.slug.toLowerCase() ||
      raw.toLowerCase().includes(`/groups/${group.slug.toLowerCase()}`)
    ) {
      return group;
    }
  }
  return null;
}

function extractPostId(url, fallbackKey) {
  const text = String(url || '').trim();
  const match = text.match(/(?:posts|permalink|multi_permalinks)[\/=](\d{6,})/i)
    || text.match(/story_fbid=(\d{6,})/i);
  if (match) return match[1];
  return 'fb-' + crypto.createHash('sha256').update(text || fallbackKey).digest('hex').slice(0, 16);
}

function validateFbRecord(record, scope, index) {
  const errors = [];
  const group = resolveGroupSource(record);
  if (!group) errors.push('社團來源不在指定的 5 個 FB 社團內');

  const url = String(record.url || '').trim();
  if (!url || !/^https?:\/\/(?:www\.|m\.)?facebook\.com\/groups\//i.test(url)) {
    errors.push('缺少有效的 Facebook 社團貼文網址');
  }

  const category = String(record.category || '').trim().toLowerCase();
  if (!ALLOWED_CATEGORIES.has(category)) {
    errors.push(`類別不支援：${record.category || '(空)'}`);
  }

  const postedAtRaw = String(record.posted_at || '').trim();
  const postedMs = Date.parse(postedAtRaw);
  if (!postedAtRaw || !Number.isFinite(postedMs)) {
    errors.push('缺少有效的發文日期 posted_at');
  } else if (postedMs < CUTOFF_MS) {
    errors.push('發文日期早於 2025-01-01');
  }

  const soldEvidence = String(record.sale_status_evidence || '').trim();
  if (!soldEvidence) {
    errors.push('缺少明確已售出證據（sale_status_evidence）');
  }

  const priceScope = String(record.price_scope || 'unit').trim().toLowerCase();
  if (!ALLOWED_PRICE_SCOPES.has(priceScope)) {
    errors.push(`合售總價或未知價格範圍不可收錄（price_scope=${priceScope}）`);
  }

  const priceKindRaw = String(record.price_kind || 'listed').trim().toLowerCase();
  if (!['listed', 'listed_negotiable', 'confirmed'].includes(priceKindRaw)) {
    errors.push(`無效的價格種類（price_kind=${priceKindRaw}）`);
  }

  const price = Math.round(Number(record.price_ntd ?? record.price));
  if (!Number.isFinite(price) || price <= 0) {
    errors.push('缺少大於 0 的單品價格（price_ntd）');
  }

  const conditionText = String(record.condition_text || '').trim();
  const cleanCond = conditionText.replace(/非全新|幾乎全新|近全新|非未拆封/g, '');
  if (NEW_ITEM_RE.test(cleanCond)) {
    errors.push('全新或未拆封商品不納入二手行情');
  }

  const modelText = String(record.model_text || '').trim();
  let matched = null;
  if (!modelText) {
    errors.push('缺少型號原文（model_text）');
  } else if (ALLOWED_CATEGORIES.has(category)) {
    const res = matchScope(modelText, scope, category);
    if (res.level === 'exact_alias') {
      matched = res.matches[0];
    } else if (res.level === 'ambiguous') {
      errors.push(`型號模糊（命中 ${res.matches.length} 款：${res.matches.slice(0, 3).map(m => m.canonical).join(' / ')}）`);
    } else {
      errors.push(`型號原文無法精準對應統一型號表：${modelText}`);
    }
  }

  const evidenceText = String(record.evidence_text || '').trim();
  if (!evidenceText) {
    errors.push('缺少原文價格與品況摘錄（evidence_text）');
  }

  if (errors.length) {
    return { ok: false, index, errors, record };
  }

  const isConfirmed = priceKindRaw === 'confirmed';
  const dbPriceKind = isConfirmed ? 'listed' : priceKindRaw;
  const soldMarkedAt = record.sold_marked_at && Number.isFinite(Date.parse(record.sold_marked_at))
    ? new Date(Date.parse(record.sold_marked_at)).toISOString()
    : null;
  const sourceListingId = extractPostId(url, `${group.id}|${postedAtRaw}|${modelText}|${price}`);

  return {
    ok: true,
    index,
    group,
    matched,
    normalized: {
      sourceId: group.id,
      sourceListingId,
      url,
      title: String(record.title || modelText).trim().slice(0, 200),
      region: record.region ? String(record.region).trim() : null,
      postedAt: new Date(postedMs).toISOString(),
      soldMarkedAt,
      soldTimePrecision: soldMarkedAt ? 'seller_post_time' : 'title_only',
      saleStatusEvidence: soldEvidence,
      itemNo: Number.isInteger(record.item_no) && record.item_no > 0 ? record.item_no : 1,
      category,
      modelText,
      quantityListed: Number.isInteger(record.quantity_listed) && record.quantity_listed > 0 ? record.quantity_listed : 1,
      priceScope,
      lastListedPrice: price,
      confirmedSalePrice: isConfirmed ? price : null,
      priceKind: dbPriceKind,
      negotiable: priceKindRaw === 'listed_negotiable' ? 1 : 0,
      shippingNote: record.shipping_note ? String(record.shipping_note).trim() : null,
      conditionText: conditionText || null,
      warrantyText: record.warranty_text ? String(record.warranty_text).trim() : null,
      purchaseDateText: record.purchase_date_text ? String(record.purchase_date_text).trim() : null,
      purchasePrice: Number.isFinite(Number(record.purchase_price)) && Number(record.purchase_price) > 0
        ? Math.round(Number(record.purchase_price))
        : null,
      evidenceText,
      isConfirmed
    }
  };
}

async function importFbReviewedRecords(records, {
  dryRun = false,
  skipSync = false,
  scope = null,
  usedSalesDbPath = null,
  mainDbPath = null
} = {}) {
  const activeScope = scope || buildScope();
  const validated = (Array.isArray(records) ? records : []).map((rec, idx) => validateFbRecord(rec, activeScope, idx));
  const accepted = validated.filter(v => v.ok);
  const rejected = validated.filter(v => !v.ok);

  const summary = {
    dryRun,
    totalInput: validated.length,
    acceptedCount: accepted.length,
    rejectedCount: rejected.length,
    acceptedPreview: accepted.map(a => ({
      index: a.index,
      sourceId: a.normalized.sourceId,
      category: a.normalized.category,
      canonical: a.matched.canonical,
      price: a.normalized.lastListedPrice,
      priceType: a.normalized.isConfirmed ? 'confirmed' : a.normalized.priceKind,
      postedAt: a.normalized.postedAt,
      url: a.normalized.url
    })),
    rejectedItems: rejected.map(r => ({
      index: r.index,
      url: r.record?.url || '',
      model_text: r.record?.model_text || '',
      errors: r.errors
    }))
  };

  if (dryRun || accepted.length === 0) {
    return summary;
  }

  if (usedSalesDbPath) process.env.USED_SALES_DB = usedSalesDbPath;
  delete require.cache[require.resolve('./db')];
  const dbMod = require('./db');
  const db = await dbMod.init({ busyTimeout: 20000 });
  const now = new Date().toISOString();

  try {
    await db.exec('BEGIN IMMEDIATE');
    try {
      for (const group of Object.values(FB_GROUPS)) {
        await db.run(
          `INSERT OR IGNORE INTO used_sources (id, name, base_url, enabled)
           VALUES (?, ?, ?, 1)`,
          [group.id, group.name, group.baseUrl]
        );
      }

      for (const { normalized: item } of accepted) {
        await db.run(
          `INSERT INTO used_listings
           (source_id, source_listing_id, url, title, region, posted_at, first_observed_at,
            last_observed_at, sale_status, sale_status_evidence, sold_marked_at, sold_time_precision,
            collection_state, stopped_at, parse_status, parse_note, parser_version)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'sold', ?, ?, ?, 'stopped', ?, 'parsed', 'reviewed_fb_import', ?)
           ON CONFLICT(source_id, source_listing_id) DO UPDATE SET
             url = excluded.url,
             title = excluded.title,
             region = COALESCE(excluded.region, used_listings.region),
             posted_at = excluded.posted_at,
             last_observed_at = excluded.last_observed_at,
             sale_status = 'sold',
             sale_status_evidence = excluded.sale_status_evidence,
             sold_marked_at = COALESCE(excluded.sold_marked_at, used_listings.sold_marked_at),
             sold_time_precision = excluded.sold_time_precision,
             parse_status = 'parsed',
             parser_version = excluded.parser_version`,
          [
            item.sourceId, item.sourceListingId, item.url, item.title, item.region,
            item.postedAt, now, now, item.saleStatusEvidence, item.soldMarkedAt,
            item.soldTimePrecision, now, PARSER_VERSION
          ]
        );

        const listing = await db.get(
          'SELECT id FROM used_listings WHERE source_id = ? AND source_listing_id = ?',
          [item.sourceId, item.sourceListingId]
        );

        await db.run(
          `INSERT INTO used_sale_items
           (listing_id, item_no, category, model_text, quantity_listed, price_scope,
            first_observed_price, last_listed_price, confirmed_sale_price, price_kind,
            negotiable, shipping_note, condition_text, warranty_text, purchase_date_text,
            purchase_price, calibration_eligible, exclude_reason, needs_review, evidence_text, parser_version)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, NULL, 0, ?, ?)
           ON CONFLICT(listing_id, item_no) DO UPDATE SET
             category = excluded.category,
             model_text = excluded.model_text,
             quantity_listed = excluded.quantity_listed,
             price_scope = excluded.price_scope,
             last_listed_price = excluded.last_listed_price,
             confirmed_sale_price = COALESCE(excluded.confirmed_sale_price, used_sale_items.confirmed_sale_price),
             price_kind = excluded.price_kind,
             negotiable = excluded.negotiable,
             shipping_note = COALESCE(excluded.shipping_note, used_sale_items.shipping_note),
             condition_text = COALESCE(excluded.condition_text, used_sale_items.condition_text),
             warranty_text = COALESCE(excluded.warranty_text, used_sale_items.warranty_text),
             purchase_date_text = COALESCE(excluded.purchase_date_text, used_sale_items.purchase_date_text),
             purchase_price = COALESCE(excluded.purchase_price, used_sale_items.purchase_price),
             calibration_eligible = 1,
             exclude_reason = NULL,
             needs_review = 0,
             evidence_text = excluded.evidence_text,
             parser_version = excluded.parser_version`,
          [
            listing.id, item.itemNo, item.category, item.modelText, item.quantityListed, item.priceScope,
            item.lastListedPrice, item.lastListedPrice, item.confirmedSalePrice, item.priceKind,
            item.negotiable, item.shippingNote, item.conditionText, item.warrantyText, item.purchaseDateText,
            item.purchasePrice, item.evidenceText, PARSER_VERSION
          ]
        );

        await db.run(
          `INSERT OR REPLACE INTO used_price_events
           (listing_id, post_index, posted_at, by_seller, event_kind, amount, evidence_text)
           VALUES (?, 0, ?, 1, ?, ?, ?)`,
          [listing.id, item.soldMarkedAt || item.postedAt, item.isConfirmed ? 'sold_note' : 'listed', item.lastListedPrice, item.evidenceText]
        );
      }
      await db.exec('COMMIT');
    } catch (err) {
      await db.exec('ROLLBACK');
      throw err;
    }
  } finally {
    await db.close();
  }

  // 跑 classifyMarket 更新 used_sales_classification 與 used_sales_sold 視圖
  delete require.cache[require.resolve('./classify-market')];
  const { classifyMarket: runClassify } = require('./classify-market');
  summary.classification = await runClassify();

  if (!skipSync) {
    const roDb = dbMod.open();
    try {
      summary.exportedCsv = await exportSold(roDb);
      summary.priceSummary = await exportPriceSummary(roDb);
    } finally {
      await roDb.close();
    }
    summary.valuationSync = await syncUsedSalesToValuationDeals({
      usedSalesDbPath: usedSalesDbPath || dbMod.DB_PATH,
      mainDbPath: mainDbPath || undefined
    });
  }

  return summary;
}

function parseCliArgs(argv) {
  const args = { input: null, dryRun: false, skipSync: false };
  for (let i = 0; i < argv.length; i += 1) {
    if (argv[i] === '--input' && argv[i + 1]) { args.input = argv[++i]; }
    else if (argv[i].startsWith('--input=')) { args.input = argv[i].slice('--input='.length); }
    else if (argv[i] === '--dry-run') { args.dryRun = true; }
    else if (argv[i] === '--skip-sync') { args.skipSync = true; }
  }
  return args;
}

if (require.main === module) {
  const args = parseCliArgs(process.argv.slice(2));
  if (!args.input) {
    console.error('用法：node scripts/used-sales/import-fb-reviewed.js --input <json檔> [--dry-run] [--skip-sync]');
    process.exit(1);
  }
  const raw = JSON.parse(fs.readFileSync(path.resolve(args.input), 'utf8'));
  const records = Array.isArray(raw) ? raw : (raw.records || []);
  importFbReviewedRecords(records, { dryRun: args.dryRun, skipSync: args.skipSync })
    .then(result => console.log(JSON.stringify(result, null, 2)))
    .catch(err => {
      console.error('❌ FB 匯入失敗:', err);
      process.exit(1);
    });
}

module.exports = { FB_GROUPS, validateFbRecord, importFbReviewedRecords };
