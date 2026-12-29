#!/usr/bin/env node
const crypto = require('crypto');
const path = require('path');
const sqlite3 = require('sqlite3');
const { estimateElapsedMonths } = require('../../src/services/elapsed-months-estimator');

const DEFAULT_USED_SALES_DB = path.resolve(__dirname, '../../data/used-sales.db');
const DEFAULT_MAIN_DB = path.resolve(__dirname, '../../public/nmdwsm.db');

const ZH_BRAND_MAP = {
  '華碩': 'ASUS', '華擎': 'ASROCK', '技嘉': 'GIGABYTE', '微星': 'MSI',
  '金士頓': 'KINGSTON', '威剛': 'ADATA', '芝奇': 'GSKILL', '十銓': 'TEAM',
  '美光': 'CRUCIAL', '科賦': 'KLEVV', '海盜船': 'CORSAIR', '英特爾': 'INTEL',
  '超微': 'AMD', '撼訊': 'POWERCOLOR', '藍寶石': 'SAPPHIRE', '艾維克': 'EVGA',
  '宏碁': 'ACER', '索泰': 'ZOTAC', '映眾': 'INNO3D'
};

function normalizeKey(value) {
  let text = String(value || '').normalize('NFKC').toUpperCase();
  for (const [zh, en] of Object.entries(ZH_BRAND_MAP)) {
    text = text.replaceAll(zh, en);
  }
  return text.replace(/[^\p{L}\p{N}]/gu, '');
}

const RAM_PART_RE = /^(?:F[45]-|CM[HKPSTW]|KF\d|AX[45]U|AD[45]U|CT\d|CP\d|FF\d|FL\d)/i;

function extractRamPartCodes(text) {
  return (String(text || '').match(/[A-Z0-9]+(?:-[A-Z0-9]+)+|[A-Z]{2,4}\d[A-Z0-9]{8,}/gi) || [])
    .filter(token => RAM_PART_RE.test(token))
    .map(normalizeKey);
}

function buildModelCandidates(category, rawModel) {
  const raw = String(rawModel || '').trim();
  const list = [raw];
  if (category === 'cpu') {
    const ryzen = raw.match(/^R([3579])[-\s]*(\d{4}[A-Z0-9]*)(?:-?(PRO))?$/i);
    if (ryzen) {
      list.push(`Ryzen ${ryzen[1]} ${ryzen[2]}${ryzen[3] ? ' PRO' : ''}`);
      list.push(`AMD Ryzen ${ryzen[1]} ${ryzen[2]}${ryzen[3] ? ' PRO' : ''}`);
    }
    const core = raw.match(/^i([3579])[-\s]*(\d{4,5}[A-Z]*)$/i);
    if (core) {
      list.push(`Core i${core[1]}-${core[2]}`);
      list.push(`Intel Core i${core[1]}-${core[2]}`);
    }
    const ultra = raw.match(/^Ultra\s*([3579])\s*(\d{3}[A-Z]*(?:\s*Plus)?)$/i);
    if (ultra) {
      list.push(`Core Ultra ${ultra[1]} ${ultra[2]}`);
      list.push(`Intel Core Ultra ${ultra[1]} ${ultra[2]}`);
    }
  } else if (category === 'ram') {
    list.push(...extractRamPartCodes(raw));
  }
  return [...new Set(list.map(normalizeKey).filter(Boolean))];
}

function openReadOnly(dbPath) {
  return new Promise((resolve, reject) => {
    const conn = new sqlite3.Database(dbPath, sqlite3.OPEN_READONLY, err => (err ? reject(err) : resolve(conn)));
  });
}

function queryAll(conn, sql, params = []) {
  return new Promise((resolve, reject) => {
    conn.all(sql, params, (err, rows) => (err ? reject(err) : resolve(rows || [])));
  });
}

function closeDb(conn) {
  return new Promise((resolve, reject) => {
    conn.close(err => (err ? reject(err) : resolve()));
  });
}

function makeExternalKey(row, category, canonicalModel, price) {
  const payload = [
    row['來源'] || '',
    row['網址'] || '',
    category,
    canonicalModel,
    String(price),
    row['刊登時間'] || ''
  ].join('|');
  return 'used_sales:' + crypto.createHash('sha256').update(payload).digest('hex').slice(0, 24);
}

async function syncUsedSalesToValuationDeals({
  usedSalesDbPath = DEFAULT_USED_SALES_DB,
  mainDbPath = DEFAULT_MAIN_DB
} = {}) {
  process.env.DB_PATH = mainDbPath;
  delete require.cache[require.resolve('../../public/db')];
  const mainDb = require('../../public/db');
  const mainConn = await mainDb.initDatabase();
  const soldConn = await openReadOnly(usedSalesDbPath);

  const stats = {
    totalRead: 0,
    matchedModels: 0,
    syncedDeals: 0,
    skippedNoPrice: 0,
    skippedUnmatchedModel: 0,
    skippedNoElapsedMonths: 0,
    byElapsedSource: { purchase_date: 0, warranty_expiry: 0, release_date: 0 },
    byCategory: { cpu: 0, gpu: 0, motherboard: 0, ram: 0 },
    unmatchedSamples: []
  };

  try {
    const models = await mainDb.runQuery(
      'SELECT id, category, manufacturer, canonical_model, normalized_model, series, release_year FROM hardware_models'
    );
    const aliases = await mainDb.runQuery(
      `SELECT hm.id, hm.category, hma.normalized_alias
       FROM hardware_model_aliases hma
       JOIN hardware_models hm ON hm.id = hma.hardware_model_id`
    );

    const modelById = new Map(models.map(m => [m.id, m]));
    const lookup = new Map();
    for (const m of models) {
      lookup.set(`${m.category}:${m.normalized_model}`, m);
      lookup.set(`${m.category}:${normalizeKey(m.canonical_model)}`, m);
      if (m.category === 'ram') {
        for (const part of extractRamPartCodes(m.canonical_model)) {
          if (!lookup.has(`ram:${part}`)) lookup.set(`ram:${part}`, m);
        }
      }
    }
    for (const a of aliases) {
      const key = `${a.category}:${a.normalized_alias}`;
      if (!lookup.has(key)) lookup.set(key, modelById.get(a.id));
    }

    const soldRows = await queryAll(
      soldConn,
      `SELECT 來源, 網址, 標題, 刊登時間, 標記售出時間, 首次觀測時間,
              最後公開價, 確認成交價, 價格種類, 購買日期原文, 保固原文, 品況原文,
              類別, 對應型號, 型號原文
       FROM used_sales_sold`
    );
    stats.totalRead = soldRows.length;

    const matchedModelIds = new Set();
    await mainDb.runUpdate('BEGIN TRANSACTION');
    try {
      for (const row of soldRows) {
        const category = String(row['類別'] || '').trim().toLowerCase();
        const rawTargetModel = String(row['對應型號'] || '').trim();
        const confirmedPrice = Number(row['確認成交價']);
        const listedPrice = Number(row['最後公開價']);
        const isConfirmed = Number.isFinite(confirmedPrice) && confirmedPrice > 0;
        const price = isConfirmed ? confirmedPrice : listedPrice;
        if (!Number.isFinite(price) || price <= 0) {
          stats.skippedNoPrice += 1;
          continue;
        }

        const candidates = buildModelCandidates(category, rawTargetModel);
        let matched = null;
        for (const key of candidates) {
          matched = lookup.get(`${category}:${key}`);
          if (matched) break;
        }
        if (!matched) {
          stats.skippedUnmatchedModel += 1;
          if (stats.unmatchedSamples.length < 30) {
            stats.unmatchedSamples.push(`${category}:${rawTargetModel}`);
          }
          continue;
        }

        const estimated = estimateElapsedMonths({
          category,
          model: matched.canonical_model,
          series: matched.series,
          releaseYear: matched.release_year,
          soldAt: row['標記售出時間'],
          postDate: row['刊登時間'],
          firstObservedAt: row['首次觀測時間'],
          purchaseDateRaw: row['購買日期原文'],
          warrantyRaw: row['保固原文'],
          conditionRaw: row['品況原文']
        });

        if (!estimated) {
          stats.skippedNoElapsedMonths += 1;
          continue;
        }

        const rawPriceType = String(row['價格種類'] || '').trim().toLowerCase();
        const priceType = isConfirmed ? 'confirmed' : (rawPriceType || 'listed');
        const priceTypeFactor = isConfirmed ? 1.0 : (priceType === 'listed_negotiable' ? 0.9 : 0.95);
        const sampleWeight = Number((estimated.weight * priceTypeFactor).toFixed(4));
        const source = isConfirmed ? 'used_sales_confirmed' : 'used_sales_listed';
        const externalKey = makeExternalKey(row, category, matched.canonical_model, price);

        await mainDb.runUpdate(
          `INSERT INTO valuation_market_deals
           (hardware_model_id, elapsed_months, price, launch_price, sold_at, source, valid,
            external_key, elapsed_source, price_type, sample_weight)
           VALUES (?, ?, ?, NULL, ?, ?, 1, ?, ?, ?, ?)
           ON CONFLICT(external_key) WHERE external_key IS NOT NULL DO UPDATE SET
             hardware_model_id = excluded.hardware_model_id,
             elapsed_months = excluded.elapsed_months,
             price = excluded.price,
             sold_at = excluded.sold_at,
             source = excluded.source,
             valid = 1,
             elapsed_source = excluded.elapsed_source,
             price_type = excluded.price_type,
             sample_weight = excluded.sample_weight`,
          [
            matched.id,
            estimated.elapsedMonths,
            price,
            estimated.soldAt,
            source,
            externalKey,
            estimated.elapsedSource,
            priceType,
            sampleWeight
          ]
        );

        matchedModelIds.add(matched.id);
        stats.syncedDeals += 1;
        stats.byElapsedSource[estimated.elapsedSource] = (stats.byElapsedSource[estimated.elapsedSource] || 0) + 1;
        stats.byCategory[category] = (stats.byCategory[category] || 0) + 1;
      }
      await mainDb.runUpdate('COMMIT');
    } catch (err) {
      await mainDb.runUpdate('ROLLBACK');
      throw err;
    }

    stats.matchedModels = matchedModelIds.size;
    return stats;
  } finally {
    await closeDb(soldConn);
    await closeDb(mainConn);
  }
}

if (require.main === module) {
  syncUsedSalesToValuationDeals()
    .then(stats => {
      console.log('=== used-sales.db -> valuation_market_deals 同步完成 ===');
      console.log(JSON.stringify(stats, null, 2));
    })
    .catch(err => {
      console.error('❌ 同步失敗:', err);
      process.exit(1);
    });
}

module.exports = { syncUsedSalesToValuationDeals };
