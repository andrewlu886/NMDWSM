const sqlite3 = require('sqlite3').verbose();
const fs = require('fs');
const path = require('path');
const { seedImportedReferencePrices } = require('../src/data/imported-reference-prices');
const { seedScreenshotReferencePrices } = require('../src/data/screenshot-reference-prices');
const { seedUnifiedHardwareCatalog } = require('../src/data/unified-hardware-catalog');
const { extractHardwareTaxonomy } = require('../src/services/hardware-taxonomy');
const {
  hardwareModels,
  brandAliases,
  warrantyRules,
  amdGpuPricingModels,
  intelCpuPricingModels
} = require('../src/data/hardware-catalog');
const { valuationFormulaRules } = require('../src/data/valuation-formulas');
const { recordObservation, groupEntities } = require('../src/services/used-price-archive');

const DB_PATH = process.env.DB_PATH || path.join(__dirname, 'nmdwsm.db');
let db = null;

function initDatabase() {
  return new Promise((resolve, reject) => {
    const dbDir = path.dirname(DB_PATH);
    if (!fs.existsSync(dbDir)) fs.mkdirSync(dbDir, { recursive: true });

    db = new sqlite3.Database(DB_PATH, (err) => {
      if (err) return reject(err);

      db.run('PRAGMA foreign_keys = ON');
      db.exec(`
        CREATE TABLE IF NOT EXISTS hardware_models (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          category TEXT NOT NULL,
          manufacturer TEXT NOT NULL,
          canonical_model TEXT NOT NULL,
          normalized_model TEXT NOT NULL,
          series TEXT NOT NULL,
          release_year INTEGER,
          is_selectable INTEGER NOT NULL DEFAULT 1,
          UNIQUE(category, normalized_model)
        );

        CREATE TABLE IF NOT EXISTS hardware_model_aliases (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          hardware_model_id INTEGER NOT NULL,
          alias TEXT NOT NULL,
          normalized_alias TEXT NOT NULL,
          UNIQUE(hardware_model_id, normalized_alias),
          FOREIGN KEY (hardware_model_id) REFERENCES hardware_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS hardware_brand_aliases (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          canonical_brand TEXT NOT NULL,
          alias TEXT NOT NULL,
          normalized_alias TEXT NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS hardware_warranty_rules (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          rule_key TEXT NOT NULL UNIQUE,
          category TEXT NOT NULL,
          brand TEXT,
          match_type TEXT NOT NULL,
          match_value TEXT,
          warranty_type TEXT NOT NULL DEFAULT 'months',
          base_months INTEGER,
          extension_months INTEGER NOT NULL DEFAULT 0,
          registration_required INTEGER NOT NULL DEFAULT 0,
          valid_from TEXT,
          valid_to TEXT,
          priority INTEGER NOT NULL DEFAULT 0,
          source_url TEXT,
          source_checked_at TEXT
        );

        CREATE TABLE IF NOT EXISTS hardware_gpu_pricing_models (
          hardware_model_id INTEGER PRIMARY KEY,
          generation INTEGER NOT NULL,
          vram_gb REAL NOT NULL,
          launch_price_ntd INTEGER NOT NULL,
          floor_price_ntd INTEGER NOT NULL,
          latest_generation INTEGER NOT NULL DEFAULT 9,
          landing_coefficient REAL NOT NULL DEFAULT -0.040,
          market_factor REAL NOT NULL DEFAULT 0,
          model_version TEXT NOT NULL,
          FOREIGN KEY (hardware_model_id) REFERENCES hardware_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS hardware_cpu_pricing_models (
          hardware_model_id INTEGER PRIMARY KEY,
          reference_price_ntd INTEGER NOT NULL,
          source_name TEXT NOT NULL,
          source_url TEXT NOT NULL,
          source_checked_at TEXT NOT NULL,
          FOREIGN KEY (hardware_model_id) REFERENCES hardware_models(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS valuation_formula_rules (
          formula_key TEXT PRIMARY KEY,
          category TEXT NOT NULL,
          config_json TEXT NOT NULL,
          source_name TEXT NOT NULL DEFAULT 'project-default',
          updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS valuation_market_deals (
          id INTEGER PRIMARY KEY,
          hardware_model_id INTEGER NOT NULL REFERENCES hardware_models(id) ON DELETE CASCADE,
          elapsed_months REAL NOT NULL CHECK(elapsed_months >= 0),
          price REAL NOT NULL CHECK(price > 0),
          launch_price REAL CHECK(launch_price > 0),
          sold_at TEXT,
          source TEXT NOT NULL DEFAULT 'sale',
          valid INTEGER NOT NULL DEFAULT 1,
          external_key TEXT,
          elapsed_source TEXT,
          price_type TEXT,
          sample_weight REAL NOT NULL DEFAULT 1.0
        );
        CREATE INDEX IF NOT EXISTS idx_valuation_deals ON valuation_market_deals(hardware_model_id, sold_at);
        CREATE UNIQUE INDEX IF NOT EXISTS idx_valuation_benchmark
          ON valuation_market_deals(hardware_model_id, elapsed_months) WHERE source = 'amd_workbook';
        CREATE UNIQUE INDEX IF NOT EXISTS idx_valuation_deals_external_key
          ON valuation_market_deals(external_key) WHERE external_key IS NOT NULL;

        CREATE TABLE IF NOT EXISTS exchange_rates (
          currency_pair TEXT PRIMARY KEY,
          rate REAL NOT NULL CHECK (rate > 0),
          source TEXT NOT NULL,
          source_url TEXT NOT NULL,
          quote_date TEXT,
          cache_date TEXT NOT NULL,
          fetched_at INTEGER NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_hardware_models_category_normalized
          ON hardware_models(category, normalized_model);
        CREATE INDEX IF NOT EXISTS idx_hardware_aliases_normalized
          ON hardware_model_aliases(normalized_alias);
        CREATE TABLE IF NOT EXISTS used_price_history (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          keyword TEXT NOT NULL,
          category TEXT NOT NULL DEFAULT 'general',
          platform TEXT NOT NULL,
          product_name TEXT NOT NULL,
          price_ntd INTEGER NOT NULL,
          is_sold INTEGER NOT NULL DEFAULT 0,
          sales_count INTEGER NOT NULL DEFAULT 0,
          url TEXT NOT NULL DEFAULT '',
          recorded_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_warranty_rules_category_priority
          ON hardware_warranty_rules(category, priority DESC);
        CREATE INDEX IF NOT EXISTS idx_used_price_sold
          ON used_price_history(is_sold, recorded_at);

        CREATE TABLE IF NOT EXISTS ptt_price_history (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          keyword TEXT NOT NULL,
          category TEXT NOT NULL DEFAULT 'general',
          platform TEXT NOT NULL,
          product_name TEXT NOT NULL,
          price_ntd INTEGER NOT NULL,
          is_sold INTEGER NOT NULL DEFAULT 0,
          posted_at TEXT,
          url TEXT NOT NULL UNIQUE,
          recorded_at TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_ptt_price_keyword_time
          ON ptt_price_history(keyword, posted_at);

        CREATE TABLE IF NOT EXISTS used_price_events (
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          identity TEXT NOT NULL,
          observed_at TEXT NOT NULL,
          status TEXT NOT NULL,
          price_ntd INTEGER,
          sale_state TEXT,
          price_judged INTEGER,
          reason TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_used_price_events_identity
          ON used_price_events(identity, observed_at);
      `, (initErr) => {
        if (initErr) return reject(initErr);

        migrateUsedPriceHistory()
          .then(migrateHardwareAndValuationTables)
          .then(seedHardwareCatalog)
          .then(() => resolve(db))
          .catch(reject);
      });
    });
  });
}

// One row per listing for the used price archive (src/services/used-price-archive.js): the listing's identity, the
// model it was filed under, whether a same-SKU reference judged its price, and when it was first and last seen.
// Rows written before these columns existed keep identity NULL and stay out of the statistics.
const USED_PRICE_COLUMNS = [
  ['identity', 'TEXT'], ['model_key', 'TEXT'], ['sku', 'TEXT'], ['keywords', 'TEXT'], ['sale_state', 'TEXT'],
  ['price_judged', 'INTEGER NOT NULL DEFAULT 0'], ['status', 'TEXT'], ['first_seen', 'TEXT'], ['last_seen', 'TEXT']
];

async function migrateUsedPriceHistory() {
  const existing = new Set((await runQuery('PRAGMA table_info(used_price_history)')).map(column => column.name));
  for (const [name, type] of USED_PRICE_COLUMNS) {
    if (!existing.has(name)) await runUpdate(`ALTER TABLE used_price_history ADD COLUMN ${name} ${type}`);
  }
  await runUpdate('CREATE UNIQUE INDEX IF NOT EXISTS idx_used_price_identity ON used_price_history(identity) WHERE identity IS NOT NULL');
}

const VALUATION_DEAL_EXTRA_COLUMNS = [
  ['external_key', 'TEXT'],
  ['elapsed_source', 'TEXT'],
  ['price_type', 'TEXT'],
  ['sample_weight', 'REAL NOT NULL DEFAULT 1.0']
];

async function migrateHardwareAndValuationTables() {
  const hmCols = new Set((await runQuery('PRAGMA table_info(hardware_models)')).map(column => column.name));
  if (!hmCols.has('is_selectable')) {
    await runUpdate('ALTER TABLE hardware_models ADD COLUMN is_selectable INTEGER NOT NULL DEFAULT 1');
  }
  const dealCols = new Set((await runQuery('PRAGMA table_info(valuation_market_deals)')).map(column => column.name));
  for (const [name, type] of VALUATION_DEAL_EXTRA_COLUMNS) {
    if (!dealCols.has(name)) {
      await runUpdate(`ALTER TABLE valuation_market_deals ADD COLUMN ${name} ${type}`);
    }
  }
  await runUpdate(
    'CREATE UNIQUE INDEX IF NOT EXISTS idx_valuation_deals_external_key ON valuation_market_deals(external_key) WHERE external_key IS NOT NULL'
  );
}

function runQuery(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.all(sql, params, (err, rows) => err ? reject(err) : resolve(rows));
  });
}

function runQueryOne(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.get(sql, params, (err, row) => err ? reject(err) : resolve(row));
  });
}

function runUpdate(sql, params = []) {
  return new Promise((resolve, reject) => {
    db.run(sql, params, function(err) {
      if (err) reject(err);
      else resolve({ id: this.lastID, changes: this.changes });
    });
  });
}

function normalizeHardwareText(value) {
  return String(value || '')
    .normalize('NFKC')
    .toUpperCase()
    .replace(/[^\p{L}\p{N}]/gu, '');
}

async function seedHardwareCatalog() {
  await runUpdate('BEGIN TRANSACTION');
  try {
    await runUpdate(
      `DELETE FROM hardware_models
       WHERE category = 'cpu' AND manufacturer = 'Intel'
         AND series IN ('Core 10th Gen', 'Core 11th Gen')`
    );
    await runUpdate(
      `DELETE FROM hardware_models
       WHERE category = 'cpu' AND manufacturer = 'Intel'
         AND normalized_model = ?`,
      [normalizeHardwareText('Core Ultra 7 365K')]
    );

    for (const item of hardwareModels) {
      const normalizedModel = normalizeHardwareText(item.canonicalModel);
      await runUpdate(
        `INSERT INTO hardware_models
         (category, manufacturer, canonical_model, normalized_model, series, release_year)
         VALUES (?, ?, ?, ?, ?, ?)
         ON CONFLICT(category, normalized_model) DO UPDATE SET
           manufacturer = excluded.manufacturer,
           canonical_model = excluded.canonical_model,
           series = excluded.series,
           release_year = excluded.release_year
         WHERE hardware_models.manufacturer IS NOT excluded.manufacturer
            OR hardware_models.canonical_model IS NOT excluded.canonical_model
            OR hardware_models.series IS NOT excluded.series
            OR hardware_models.release_year IS NOT excluded.release_year`,
        [item.category, item.manufacturer, item.canonicalModel, normalizedModel, item.series, item.releaseYear]
      );
      const model = await runQueryOne(
        'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
        [item.category, normalizedModel]
      );
      const pricingItem = item.category === 'gpu' && item.manufacturer === 'AMD'
        ? amdGpuPricingModels.find(candidate => candidate.canonicalModel === item.canonicalModel)
        : null;
      const aliases = [
        item.canonicalModel,
        `${item.manufacturer} ${item.canonicalModel}`,
        ...(pricingItem ? pricingItem.aliases : [])
      ];
      for (const alias of aliases) {
        await runUpdate(
          `INSERT OR IGNORE INTO hardware_model_aliases
           (hardware_model_id, alias, normalized_alias) VALUES (?, ?, ?)`,
          [model.id, alias, normalizeHardwareText(alias)]
        );
      }
    }

    for (const item of amdGpuPricingModels) {
      const model = await runQueryOne(
        'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
        ['gpu', normalizeHardwareText(item.canonicalModel)]
      );
      if (!model) throw new Error(`找不到 AMD 顯示卡型號：${item.canonicalModel}`);
      await runUpdate(
        `INSERT INTO hardware_gpu_pricing_models
         (hardware_model_id, generation, vram_gb, launch_price_ntd, floor_price_ntd,
          latest_generation, landing_coefficient, market_factor, model_version)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
         ON CONFLICT(hardware_model_id) DO UPDATE SET
           generation = excluded.generation,
           vram_gb = excluded.vram_gb,
           launch_price_ntd = excluded.launch_price_ntd,
           floor_price_ntd = excluded.floor_price_ntd,
           latest_generation = excluded.latest_generation,
           landing_coefficient = excluded.landing_coefficient,
           market_factor = excluded.market_factor,
           model_version = excluded.model_version
         WHERE hardware_gpu_pricing_models.generation IS NOT excluded.generation
            OR hardware_gpu_pricing_models.vram_gb IS NOT excluded.vram_gb
            OR hardware_gpu_pricing_models.launch_price_ntd IS NOT excluded.launch_price_ntd
            OR hardware_gpu_pricing_models.floor_price_ntd IS NOT excluded.floor_price_ntd
            OR hardware_gpu_pricing_models.latest_generation IS NOT excluded.latest_generation
            OR hardware_gpu_pricing_models.landing_coefficient IS NOT excluded.landing_coefficient
            OR hardware_gpu_pricing_models.market_factor IS NOT excluded.market_factor
            OR hardware_gpu_pricing_models.model_version IS NOT excluded.model_version`,
        [
          model.id, item.generation, item.vramGb, item.launchPriceNtd, item.floorPriceNtd,
          item.latestGeneration, item.landingCoefficient, item.marketFactor, item.modelVersion
        ]
      );
    }

    // CPU 價格由資料庫維護，初始清單只補入尚未存在的價格。
    for (const item of intelCpuPricingModels) {
      const model = await runQueryOne(
        'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
        ['cpu', normalizeHardwareText(item.canonicalModel)]
      );
      if (!model) throw new Error(`找不到 Intel CPU 型號：${item.canonicalModel}`);
      await runUpdate(
        `INSERT INTO hardware_cpu_pricing_models
         (hardware_model_id, reference_price_ntd, source_name, source_url, source_checked_at)
         VALUES (?, ?, ?, ?, ?)
         ON CONFLICT(hardware_model_id) DO NOTHING`,
        [model.id, item.referencePriceNtd, item.sourceName, item.sourceUrl, item.sourceCheckedAt]
      );
    }

    for (const [canonicalBrand, aliases] of Object.entries(brandAliases)) {
      for (const alias of aliases) {
        await runUpdate(
          `INSERT INTO hardware_brand_aliases
           (canonical_brand, alias, normalized_alias) VALUES (?, ?, ?)
           ON CONFLICT(normalized_alias) DO UPDATE SET
             canonical_brand = excluded.canonical_brand,
             alias = excluded.alias
           WHERE hardware_brand_aliases.canonical_brand IS NOT excluded.canonical_brand
              OR hardware_brand_aliases.alias IS NOT excluded.alias`,
          [canonicalBrand, alias, normalizeHardwareText(alias)]
        );
      }
    }

    for (const rule of warrantyRules) {
      await runUpdate(
        `INSERT INTO hardware_warranty_rules
         (rule_key, category, brand, match_type, match_value, warranty_type,
          base_months, extension_months, registration_required, valid_from,
          valid_to, priority, source_url, source_checked_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
         ON CONFLICT(rule_key) DO UPDATE SET
           category = excluded.category,
           brand = excluded.brand,
           match_type = excluded.match_type,
           match_value = excluded.match_value,
           warranty_type = excluded.warranty_type,
           base_months = excluded.base_months,
           extension_months = excluded.extension_months,
           registration_required = excluded.registration_required,
           valid_from = excluded.valid_from,
           valid_to = excluded.valid_to,
           priority = excluded.priority,
           source_url = excluded.source_url,
           source_checked_at = excluded.source_checked_at
         WHERE hardware_warranty_rules.category IS NOT excluded.category
            OR hardware_warranty_rules.brand IS NOT excluded.brand
            OR hardware_warranty_rules.match_type IS NOT excluded.match_type
            OR hardware_warranty_rules.match_value IS NOT excluded.match_value
            OR hardware_warranty_rules.warranty_type IS NOT excluded.warranty_type
            OR hardware_warranty_rules.base_months IS NOT excluded.base_months
            OR hardware_warranty_rules.extension_months IS NOT excluded.extension_months
            OR hardware_warranty_rules.registration_required IS NOT excluded.registration_required
            OR hardware_warranty_rules.valid_from IS NOT excluded.valid_from
            OR hardware_warranty_rules.valid_to IS NOT excluded.valid_to
            OR hardware_warranty_rules.priority IS NOT excluded.priority
            OR hardware_warranty_rules.source_url IS NOT excluded.source_url
            OR hardware_warranty_rules.source_checked_at IS NOT excluded.source_checked_at`,
        [
          rule.key, rule.category, rule.brand || null, rule.matchType, rule.matchValue || null,
          rule.warrantyType, rule.baseMonths ?? null, rule.extensionMonths || 0,
          rule.registrationRequired ? 1 : 0, rule.validFrom || null, rule.validTo || null,
          rule.priority, rule.sourceUrl || null, '2026-08-31'
        ]
      );
    }

    for (const [formulaKey, config] of Object.entries(valuationFormulaRules)) {
      const category = {
        conditionFactors: 'peripheral', peripheralBrandTiers: 'peripheral',
        intelProfiles: 'cpu', amdGpu: 'gpu', nvidiaGpu: 'gpu',
        motherboard: 'motherboard', ram: 'ram'
      }[formulaKey] || 'generic';
      const isNvidiaFormula = formulaKey === 'nvidiaGpu';
      const isRamFormula = formulaKey === 'ram';
      await runUpdate(
        `INSERT INTO valuation_formula_rules
         (formula_key, category, config_json, source_name, updated_at)
         VALUES (?, ?, ?, ?, ?)
         ON CONFLICT(formula_key) DO UPDATE SET
           category = excluded.category,
           config_json = excluded.config_json,
           source_name = excluded.source_name,
           updated_at = excluded.updated_at
         WHERE excluded.formula_key = 'ram'`,
        [formulaKey, category, JSON.stringify(config),
          isNvidiaFormula ? '使用者提供的 NVIDIA 公式圖'
            : isRamFormula ? '使用者提供的記憶體公式圖（原價已含 e^K）' : 'project-default',
          isNvidiaFormula || isRamFormula ? '2026-09-15' : '2026-09-14']
      );
    }

    // 修正誤套到 5090 的圖片係數，並更新舊版 5080；保留其他自訂規則。
    const nvidiaRow = await runQueryOne(
      'SELECT config_json FROM valuation_formula_rules WHERE formula_key = ?', ['nvidiaGpu']
    );
    if (nvidiaRow) {
      const nvidiaConfig = JSON.parse(nvidiaRow.config_json);
      const old5090 = nvidiaConfig['5090'];
      const old5080 = nvidiaConfig['5080'];
      const isOriginal5090 = old5090?.k === 0.035 && old5090.warrantyRates?.['36'] === 0.030 &&
        old5090.warrantyRates?.['48'] === 0.024 && old5090.warrantyRates?.['60'] === 0.018;
      const isMistaken5090 = old5090?.k === 0.017 && old5090.warrantyRates?.['36'] === 0.017 &&
        old5090.warrantyRates?.['48'] === undefined && old5090.warrantyRates?.['60'] === 0.010;
      const isPrevious5080 = old5080?.k === 0.110 && old5080.warrantyRates?.['36'] === 0.023 &&
        old5080.warrantyRates?.['48'] === 0.018 && old5080.warrantyRates?.['60'] === 0.014;
      const isMisread5080 = old5080?.k === 0.110 && old5080.warrantyRates?.['36'] === 0.010 &&
        old5080.warrantyRates?.['48'] === 0.008 && old5080.warrantyRates?.['60'] === 0.006;
      const isPreviousK5080 = old5080?.k === 0.107 && old5080.warrantyRates?.['36'] === 0.008 &&
        old5080.warrantyRates?.['48'] === 0.006 && old5080.warrantyRates?.['60'] === 0.005;
      if (isOriginal5090 || isMistaken5090 || isPrevious5080 || isMisread5080 || isPreviousK5080) {
        if (isOriginal5090 || isMistaken5090) nvidiaConfig['5090'] = valuationFormulaRules.nvidiaGpu['5090'];
        if (isPrevious5080 || isMisread5080 || isPreviousK5080) nvidiaConfig['5080'] = valuationFormulaRules.nvidiaGpu['5080'];
        await runUpdate(
          `UPDATE valuation_formula_rules
           SET config_json = ?, source_name = ?, updated_at = ? WHERE formula_key = ?`,
          [JSON.stringify(nvidiaConfig), '使用者提供的 NVIDIA 公式圖；5080 係數更新為 0.024',
            '2026-09-19', 'nvidiaGpu']
        );
      }
    }

    await seedImportedReferencePrices(runUpdate);
    await seedScreenshotReferencePrices(runUpdate, runQueryOne);
    await seedUnifiedHardwareCatalog(runUpdate, runQueryOne);
    for (const [model, ...prices] of require('../src/data/valuation-benchmarks')) {
      for (const [index, price] of prices.entries()) {
        await runUpdate(`INSERT OR IGNORE INTO valuation_market_deals
          (hardware_model_id, elapsed_months, price, source)
          SELECT id, ?, ?, 'amd_workbook' FROM hardware_models
          WHERE category = 'gpu' AND normalized_model = ?`,
        [(index + 1) * 12, price, normalizeHardwareText(model)]);
      }
    }
    await runUpdate('COMMIT');
  } catch (error) {
    await runUpdate('ROLLBACK');
    throw error;
  }
}

async function normalizeBrand(value) {
  const normalized = normalizeHardwareText(value);
  if (!normalized) return '';
  const alias = await runQueryOne(
    'SELECT canonical_brand FROM hardware_brand_aliases WHERE normalized_alias = ?',
    [normalized]
  );
  return alias ? alias.canonical_brand : String(value || '').trim();
}

function formatModel(row) {
  if (!row) return null;
  return {
    id: row.id,
    category: row.category,
    manufacturer: row.manufacturer,
    canonicalModel: row.canonical_model,
    series: row.series,
    releaseYear: row.release_year,
    isSelectable: row.is_selectable === undefined ? true : Boolean(row.is_selectable)
  };
}

async function findHardwareModel({ category, modelId, model, strictModelMatch = false }) {
  if (modelId) {
    return formatModel(await runQueryOne(
      'SELECT * FROM hardware_models WHERE id = ? AND category = ?',
      [Number(modelId), category]
    ));
  }

  const normalized = normalizeHardwareText(model);
  if (!normalized) return null;
  let row = await runQueryOne(
    `SELECT DISTINCT hm.* FROM hardware_models hm
     LEFT JOIN hardware_model_aliases hma ON hma.hardware_model_id = hm.id
     WHERE hm.category = ? AND (hm.normalized_model = ? OR hma.normalized_alias = ?)
     LIMIT 1`,
    [category, normalized, normalized]
  );
  if (row) return formatModel(row);
  if (strictModelMatch) return null;

  const candidates = await runQuery('SELECT * FROM hardware_models WHERE category = ?', [category]);
  row = candidates
    .filter((candidate) => normalized.includes(candidate.normalized_model))
    .sort((a, b) => b.normalized_model.length - a.normalized_model.length)[0];
  return formatModel(row);
}

async function getValuationFormulaConfig() {
  const rows = await runQuery('SELECT formula_key, config_json FROM valuation_formula_rules');
  return rows.reduce((config, row) => {
    try {
      config[row.formula_key] = JSON.parse(row.config_json);
    } catch (error) {
      throw new Error(`估價規則資料格式錯誤：${row.formula_key}`);
    }
    return config;
  }, {});
}

async function findGpuPricingModel(model) {
  if (!model || model.category !== 'gpu') return null;
  const variant = await runQueryOne(
    'SELECT * FROM hardware_gpu_variant_specs WHERE hardware_model_id = ?', [model.id]
  );
  if (!variant && model.manufacturer !== 'AMD') return null;
  const row = variant
    ? await runQueryOne(
      `SELECT pricing.* FROM hardware_gpu_pricing_models pricing
       JOIN hardware_models base ON base.id = pricing.hardware_model_id
       WHERE base.category = 'gpu' AND base.manufacturer = 'AMD' AND base.normalized_model = ?`,
      [normalizeHardwareText(variant.base_model)]
    )
    : await runQueryOne(
      'SELECT * FROM hardware_gpu_pricing_models WHERE hardware_model_id = ?', [model.id]
    );
  if (!row) return null;
  return {
    generation: row.generation,
    vramGb: variant ? variant.vram_gb : row.vram_gb,
    launchPriceNtd: row.launch_price_ntd,
    floorPriceNtd: row.floor_price_ntd,
    latestGeneration: row.latest_generation,
    landingCoefficient: row.landing_coefficient,
    marketFactor: row.market_factor,
    modelVersion: row.model_version
  };
}

async function findCpuPricingModel(model) {
  if (!model || model.category !== 'cpu' || model.manufacturer !== 'Intel') return null;
  const row = await runQueryOne(
    'SELECT * FROM hardware_cpu_pricing_models WHERE hardware_model_id = ?',
    [model.id]
  );
  if (!row) return null;
  return {
    referencePriceNtd: row.reference_price_ntd,
    sourceName: row.source_name,
    sourceUrl: row.source_url,
    sourceCheckedAt: row.source_checked_at
  };
}

async function findReferencePrice(model) {
  if (!model) return null;
  if (model.category === 'motherboard') {
    const product = await runQueryOne(
      'SELECT * FROM hardware_motherboard_product_chipsets WHERE hardware_model_id = ?',
      [model.id]
    );
    if (product) {
      const retail = await runQueryOne(
        `SELECT * FROM hardware_reference_prices
         WHERE category = 'motherboard' AND brand = ? AND model = ?
           AND offer_type = 'standalone' ORDER BY imported_at DESC LIMIT 1`,
        [model.manufacturer, model.canonicalModel.slice(model.manufacturer.length + 1)]
      );
      const baseline = await runQueryOne(
        `SELECT * FROM hardware_motherboard_base_prices
         WHERE platform = ? AND (chipset = ? OR (' / ' || chipset || ' / ') LIKE ?)
         ORDER BY imported_at DESC LIMIT 1`,
        [product.platform, product.chipset, `% / ${product.chipset} / %`]
      );
      if (baseline) return {
        priceNtd: baseline.base_price_ntd, basis: 'chipset_base',
        source: baseline.source_file, notes: baseline.price_basis,
        productPriceNtd: retail?.price_ntd ?? null,
        productPriceSource: retail?.source_file ?? null
      };
      if (retail) return {
        priceNtd: retail.price_ntd, basis: 'retail_fallback',
        source: retail.source_file,
        notes: '尚無估價參考價，例外使用截圖商品單買價估價'
      };
      return null;
    }
    const rows = await runQuery('SELECT * FROM hardware_motherboard_base_prices');
    const row = rows.find(r => normalizeHardwareText(`${r.platform} ${r.chipset}`) === normalizeHardwareText(model.canonicalModel));
    return row ? { priceNtd: row.base_price_ntd, basis: 'chipset_base', source: row.source_file, notes: row.price_basis } : null;
  }
  const rows = await runQuery("SELECT * FROM hardware_reference_prices WHERE category = ? AND offer_type = 'standalone' ORDER BY imported_at DESC", [model.category]);
  const row = rows.find(r => r.brand === model.manufacturer &&
    [r.model, `${r.brand} ${r.model}`].some(name => normalizeHardwareText(name) === normalizeHardwareText(model.canonicalModel)));
  return row ? { priceNtd: row.price_ntd, basis: 'reference', source: row.source_file, notes: row.notes } : null;
}

async function resolveWarranty({ category, brand, model, elapsedMonths = 0, extensionRegistered = 'unknown' }) {
  const canonicalBrand = await normalizeBrand(brand || (model && model.manufacturer));
  const rules = await runQuery(
    'SELECT * FROM hardware_warranty_rules WHERE category = ? ORDER BY priority DESC',
    [category]
  );
  const normalizedModel = normalizeHardwareText(model && model.canonicalModel);
  const normalizedSeries = normalizeHardwareText(model && model.series);

  const rule = rules.find((candidate) => {
    if (!model && candidate.match_type !== 'category_default') return false;
    if (candidate.brand && candidate.brand !== canonicalBrand) return false;
    if (candidate.match_type === 'exact_model') {
      return normalizedModel === normalizeHardwareText(candidate.match_value);
    }
    if (candidate.match_type === 'series') {
      return normalizedSeries.startsWith(normalizeHardwareText(candidate.match_value));
    }
    if (candidate.match_type === 'brand_category') return true;
    return candidate.match_type === 'category_default';
  });

  const elapsed = Math.max(0, Number(elapsedMonths) || 0);
  const appliesExtension = Boolean(rule.registration_required && extensionRegistered === 'yes');
  const totalMonths = rule.warranty_type === 'months'
    ? Number(rule.base_months || 0) + (appliesExtension ? Number(rule.extension_months || 0) : 0)
    : null;
  const remainingMonths = totalMonths === null ? null : Math.max(totalMonths - elapsed, 0);

  return {
    type: rule.warranty_type,
    baseMonths: rule.base_months,
    extensionMonths: rule.extension_months,
    totalMonths,
    elapsedMonths: elapsed,
    remainingMonths,
    expiredByMonths: totalMonths === null ? null : Math.max(elapsed - totalMonths, 0),
    isExpired: totalMonths === null ? false : elapsed > totalMonths,
    extensionAvailable: Boolean(rule.extension_months),
    registrationRequired: Boolean(rule.registration_required),
    registrationApplied: appliesExtension,
    matchLevel: model ? rule.match_type : 'category_default',
    sourceUrl: rule.source_url || null,
    checkedAt: rule.source_checked_at || null,
    note: rule.warranty_type === 'limited_lifetime'
      ? '有限終身保固，實際資格以原廠條款為準。'
      : '保固為規則推定，最終以序號、發票與原廠判定為準。'
  };
}

const HardwareCatalog = {
  async listModels({ category, includeUnselectable = false }) {
    if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(category)) return [];
    const selectableClause = includeUnselectable ? '' : 'AND is_selectable = 1';
    const rows = await runQuery(
      `SELECT id, category, manufacturer, canonical_model, series, release_year, is_selectable
       FROM hardware_models
       WHERE category = ? ${selectableClause}
       ORDER BY COALESCE(release_year, 0) DESC, manufacturer COLLATE NOCASE, canonical_model COLLATE NOCASE`,
      [category]
    );
    return Promise.all(rows.map(async row => {
      const model = formatModel(row);
      model.cpuPricing = await findCpuPricingModel(model);
      model.gpuPricing = await findGpuPricingModel(model);
      model.referencePrice = await findReferencePrice(model);
      return model;
    }));
  },

  async searchModels({ category, brand, query, limit = 8, includeUnselectable = false }) {
    const normalizedQuery = normalizeHardwareText(query);
    if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(category) || !normalizedQuery) return [];
    const safeLimit = Math.min(Math.max(Number(limit) || 8, 1), 20);
    const selectableClause = includeUnselectable ? '' : 'AND hm.is_selectable = 1';
    const rows = await runQuery(
      `SELECT DISTINCT hm.* FROM hardware_models hm
       LEFT JOIN hardware_model_aliases hma ON hma.hardware_model_id = hm.id
       WHERE hm.category = ? ${selectableClause}
         AND (hm.normalized_model LIKE ? OR hma.normalized_alias LIKE ?
              OR ? LIKE '%' || hm.normalized_model || '%'
              OR ? LIKE '%' || hma.normalized_alias || '%')
       ORDER BY CASE WHEN hm.normalized_model LIKE ? OR hma.normalized_alias LIKE ? THEN 0 ELSE 1 END,
                hm.release_year DESC, hm.canonical_model ASC
       LIMIT ?`,
      [
        category,
        `%${normalizedQuery}%`,
        `%${normalizedQuery}%`,
        normalizedQuery,
        normalizedQuery,
        `%${normalizedQuery}%`,
        `%${normalizedQuery}%`,
        safeLimit
      ]
    );
    return Promise.all(rows.map(async (row) => {
      const item = formatModel(row);
      item.warranty = await resolveWarranty({ category, brand, model: item, elapsedMonths: 0 });
      item.gpuPricing = await findGpuPricingModel(item);
      item.cpuPricing = await findCpuPricingModel(item);
      item.referencePrice = await findReferencePrice(item);
      return item;
    }));
  },

  async resolveValuationInput(input) {
    const model = await findHardwareModel(input);
    const gpuPricing = await findGpuPricingModel(model);
    const cpuPricing = await findCpuPricingModel(model);
    const referencePrice = await findReferencePrice(model);
    const warranty = await resolveWarranty({
      category: input.category,
      brand: input.brand,
      model,
      elapsedMonths: input.elapsedMonths,
      extensionRegistered: input.extensionRegistered
    });
    return {
      model,
      gpuPricing,
      cpuPricing,
      referencePrice,
      warranty,
      canonicalBrand: await normalizeBrand(input.brand || (model && model.manufacturer))
    };
  },

  async getExchangeRate(currencyPair = 'USD/TWD') {
    const row = await runQueryOne('SELECT * FROM exchange_rates WHERE currency_pair = ?', [currencyPair]);
    if (!row) return null;
    return {
      rate: row.rate,
      source: row.source,
      sourceUrl: row.source_url,
      quoteDate: row.quote_date,
      cacheDate: row.cache_date,
      fetchedAt: row.fetched_at
    };
  },

  async saveExchangeRate(exchangeRate, currencyPair = 'USD/TWD') {
    return runUpdate(
      `INSERT INTO exchange_rates (currency_pair, rate, source, source_url, quote_date, cache_date, fetched_at)
       VALUES (?, ?, ?, ?, ?, ?, ?)
       ON CONFLICT(currency_pair) DO UPDATE SET
         rate = excluded.rate,
         source = excluded.source,
         source_url = excluded.source_url,
         quote_date = excluded.quote_date,
         cache_date = excluded.cache_date,
         fetched_at = excluded.fetched_at`,
      [
        currencyPair,
        exchangeRate.rate,
        exchangeRate.source,
        exchangeRate.sourceUrl,
        exchangeRate.quoteDate || null,
        exchangeRate.cacheDate,
        exchangeRate.fetchedAt
      ]
    );
  }
};

function saveUsedPriceHistoryBatch(rows = []) {
  return new Promise((resolve) => {
    if (!db || !Array.isArray(rows) || rows.length === 0) return resolve(0);
    const nowIso = new Date().toISOString();
    const stmt = db.prepare(`
      INSERT INTO used_price_history
        (keyword, category, platform, product_name, price_ntd, is_sold, sales_count, url, recorded_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    let inserted = 0;
    db.serialize(() => {
      for (const r of rows) {
        const price = Math.round(Number(r.priceNtd ?? r.price_ntd ?? 0));
        if (!Number.isFinite(price) || price <= 0) continue;
        stmt.run(
          String(r.keyword || '').trim(),
          String(r.category || 'general').trim(),
          String(r.platform || '未知通路').trim(),
          String(r.productName || r.name || '').trim(),
          price,
          r.isSold ? 1 : 0,
          Number(r.sales || r.salesCount || 0) || 0,
          String(r.url || '').trim(),
          nowIso
        );
        inserted++;
      }
      stmt.finalize(() => resolve(inserted));
    });
  });
}

const usedPriceRecord = row => ({
  ...row,
  identity: row.identity,
  status: row.status,
  listedPrice: row.price_ntd,
  saleState: row.sale_state,
  priceJudged: Boolean(row.price_judged),
  productName: row.product_name,
  keywords: (() => { try { return JSON.parse(row.keywords || '[]'); } catch { return []; } })(),
  firstSeen: row.first_seen,
  lastSeen: row.last_seen,
  events: []
});

async function recordUsedPriceObservation(judged, observedAt, category) {
  const existing = await runQueryOne('SELECT * FROM used_price_history WHERE identity = ?', [judged.identity]);
  const records = new Map(existing ? [[judged.identity, usedPriceRecord(existing)]] : []);
  const result = recordObservation(records, judged, observedAt);
  const record = records.get(judged.identity);
  if (result === 'inserted') {
    const row = judged.row;
    await runUpdate(`INSERT INTO used_price_history
      (keyword, category, platform, product_name, price_ntd, is_sold, sales_count, url, recorded_at,
       identity, model_key, sku, keywords, sale_state, price_judged, status, first_seen, last_seen)
      VALUES (?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?, ?, ?, ?, 'stored', ?, ?)`, [
      row.keyword, row.category || category || 'general', row.platform || '未知通路', row.productName, row.listedPrice,
      row.saleState === 'sold' ? 1 : 0, row.url, record.lastSeen, row.identity, row.modelKey, row.sku,
      JSON.stringify(record.keywords), row.saleState, row.priceJudged ? 1 : 0, record.firstSeen, record.lastSeen
    ]);
  } else if (result === 'changed' || result === 'touched') {
    await runUpdate(`UPDATE used_price_history SET product_name = ?, price_ntd = ?, is_sold = ?, sale_state = ?,
      price_judged = ?, status = ?, keywords = ?, last_seen = ?, recorded_at = ? WHERE identity = ?`, [
      record.productName, record.listedPrice, record.saleState === 'sold' ? 1 : 0, record.saleState,
      record.priceJudged ? 1 : 0, record.status, JSON.stringify(record.keywords), record.lastSeen, record.lastSeen, record.identity
    ]);
  }
  for (const event of record?.events || []) {
    await runUpdate(`INSERT INTO used_price_events (identity, observed_at, status, price_ntd, sale_state, price_judged, reason)
      VALUES (?, ?, ?, ?, ?, ?, ?)`, [
      record.identity, event.at, event.status, event.listedPrice ?? null, event.saleState ?? null,
      event.priceJudged == null ? null : (event.priceJudged ? 1 : 0), event.reason ?? null
    ]);
  }
  return result;
}

// Records judgeListing results (stored or waiting for review; refusals are not observations of the listing) one
// at a time, so two searches finding the same listing never race each other.
let usedPriceQueue = Promise.resolve();
function recordUsedPriceObservations(judgedList = [], observedAt = new Date().toISOString(), { category } = {}) {
  const run = usedPriceQueue.then(async () => {
    const counts = { inserted: 0, changed: 0, touched: 0, stale: 0, skipped: 0 };
    if (!db) return counts;
    for (const judged of judgedList) {
      if (!judged?.identity || judged.decision === 'reject') continue;
      counts[await recordUsedPriceObservation(judged, observedAt, category)]++;
    }
    return counts;
  });
  usedPriceQueue = run.catch(() => {});
  return run;
}

function getUsedPriceHistoryByKeyword(keyword, limit = 120) {
  return new Promise((resolve) => {
    if (!db) return resolve([]);
    db.all(
      `SELECT keyword, category, platform, product_name, price_ntd, is_sold, sales_count, url, recorded_at
       FROM used_price_history
       WHERE LOWER(keyword) LIKE ?
       ORDER BY recorded_at DESC
       LIMIT ?`,
      [`%${String(keyword || '').trim().toLowerCase()}%`, limit],
      (err, rows) => resolve(err ? [] : (rows || []))
    );
  });
}

// Per model and sale state, only listings the archive stored with a price judged by same-SKU sales count; stored
// but unjudged ones are reported apart as unjudged_count. A suspected duplicate (the same card at the same price on
// another site) is counted once, and listings under review or written before the archive rules (identity NULL)
// count nowhere. Each row keeps the fields the endpoint always returned, plus model_key and unjudged_count.
function getUsedAndSoldMarketSummary() {
  return new Promise((resolve) => {
    const empty = { usedSummary: [], soldSummary: [], latestRecordedAt: null };
    if (!db) return resolve(empty);
    db.all(
      `SELECT identity, keyword, category, model_key, is_sold, price_ntd, price_judged, platform, product_name, url,
         first_seen, last_seen, status
       FROM used_price_history
       WHERE identity IS NOT NULL AND status = 'stored' AND price_ntd > 0`,
      [],
      (err, rows) => {
        if (err || !Array.isArray(rows)) return resolve(empty);
        const records = new Map(rows.map(row => [row.identity, {
          ...row, modelKey: row.model_key, listedPrice: row.price_ntd, productName: row.product_name, firstSeen: row.first_seen
        }]));
        const groups = new Map();
        for (const row of groupEntities(records).entities) {
          const key = `${row.model_key}|${row.is_sold}`;
          if (!groups.has(key)) groups.set(key, []);
          groups.get(key).push(row);
        }
        const summary = [...groups.values()].map(group => {
          const judged = group.filter(row => row.price_judged).map(row => row.price_ntd);
          return {
            keyword: group.map(row => row.keyword).sort()[0],
            category: group.map(row => row.category).sort()[0],
            model_key: group[0].model_key,
            is_sold: group[0].is_sold,
            sample_count: judged.length,
            min_ntd: judged.length ? Math.min(...judged) : null,
            avg_ntd: judged.length ? Math.round(judged.reduce((sum, price) => sum + price, 0) / judged.length) : null,
            max_ntd: judged.length ? Math.max(...judged) : null,
            unjudged_count: group.length - judged.length,
            latest_recorded_at: group.map(row => row.last_seen).sort().at(-1)
          };
        }).filter(row => row.sample_count > 0);
        const timestamps = rows.map(row => row.last_seen).filter(Boolean).sort();
        resolve({
          usedSummary: summary.filter(row => Number(row.is_sold) === 0),
          soldSummary: summary.filter(row => Number(row.is_sold) === 1),
          latestRecordedAt: timestamps.length ? timestamps[timestamps.length - 1] : null
        });
      }
    );
  });
}

const VALUATION_MARKET_WINDOW_DAYS = 730;

async function valuationSampleCatalog(category, options = {}) {
  const windowDays = Number.isFinite(Number(options?.windowDays)) && Number(options.windowDays) > 0
    ? Number(options.windowDays)
    : VALUATION_MARKET_WINDOW_DAYS;
  const rows = await runQuery(`
    SELECT m.id, m.category, m.canonical_model AS model, m.manufacturer, m.series,
      COALESCE(g.generation, gv_g.generation) AS rawGen,
      COALESCE(gv.vram_gb, g.vram_gb, gv_g.vram_gb) AS vramGb,
      COALESCE(d.launch_price, g.launch_price_ntd, gv_g.launch_price_ntd, c.reference_price_ntd) AS baseLaunchPrice,
      d.elapsed_months AS elapsedMonths, d.price, d.sold_at AS soldAt,
      d.source, COALESCE(d.sample_weight, 1.0) AS sampleWeight, d.elapsed_source AS elapsedSource
    FROM valuation_market_deals d
    JOIN hardware_models m ON m.id = d.hardware_model_id
    LEFT JOIN hardware_gpu_pricing_models g ON g.hardware_model_id = m.id
    LEFT JOIN hardware_gpu_variant_specs gv ON gv.hardware_model_id = m.id
    LEFT JOIN hardware_models gv_base
      ON gv.base_model IS NOT NULL AND gv_base.category = 'gpu' AND gv_base.manufacturer = 'AMD'
      AND gv_base.normalized_model = REPLACE(REPLACE(UPPER(gv.base_model), ' ', ''), '-', '')
    LEFT JOIN hardware_gpu_pricing_models gv_g ON gv_g.hardware_model_id = gv_base.id
    LEFT JOIN hardware_cpu_pricing_models c ON c.hardware_model_id = m.id
    WHERE m.category = ? AND d.valid = 1
      AND (d.source = 'amd_workbook'
           OR julianday(d.sold_at) BETWEEN julianday('now', ?) AND julianday('now', '+1 day'))
    ORDER BY m.id, (d.source = 'amd_workbook'), d.sold_at DESC, d.id`,
  [category, `-${windowDays} days`]);

  const groups = new Map();
  for (const row of rows) {
    if (!groups.has(row.id)) {
      const taxonomy = extractHardwareTaxonomy({
        category: row.category,
        model: row.model,
        manufacturer: row.manufacturer,
        series: row.series,
        gen: row.rawGen,
        vramGb: row.vramGb
      });
      groups.set(row.id, {
        id: row.id,
        category: row.category,
        model: row.model,
        manufacturer: row.manufacturer,
        series: row.series,
        chipVendor: taxonomy.chipVendor,
        chipFamily: taxonomy.chipFamily,
        gen: taxonomy.gen,
        vramGb: taxonomy.vramGb,
        launchPrice: row.baseLaunchPrice || null,
        source: row.source,
        samples: []
      });
    }
    const group = groups.get(row.id);
    if (row.source === 'amd_workbook' && group.source !== 'amd_workbook') continue;
    group.samples.push({
      elapsedMonths: row.elapsedMonths,
      price: row.price,
      soldAt: row.source === 'amd_workbook' ? null : row.soldAt,
      weight: row.sampleWeight,
      elapsedSource: row.elapsedSource || null
    });
  }

  // 對尚未有 launchPrice 的具體型號，補查 hardware_reference_prices / 主機板基準價
  const result = [...groups.values()];
  for (const group of result) {
    if (!group.launchPrice) {
      const ref = await findReferencePrice({
        id: group.id,
        category: group.category,
        manufacturer: group.manufacturer,
        canonicalModel: group.model
      });
      const preferredPrice = ref?.productPriceNtd ?? ref?.priceNtd;
      if (preferredPrice > 0) group.launchPrice = preferredPrice;
    }
  }
  return result;
}
function savePttPriceHistoryBatch(rows = []) {
  return new Promise((resolve) => {
    if (!db || !Array.isArray(rows) || rows.length === 0) return resolve(0);
    const nowIso = new Date().toISOString();
    const stmt = db.prepare(`
      INSERT OR IGNORE INTO ptt_price_history
        (keyword, category, platform, product_name, price_ntd, is_sold, posted_at, url, recorded_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `);
    let inserted = 0;
    db.serialize(() => {
      for (const r of rows) {
        const price = Math.round(Number(r.priceNtd ?? r.price_ntd ?? String(r.price ?? '').replace(/[^\d.]/g, '')));
        const url = String(r.url || '').trim();
        if (!url || !Number.isFinite(price) || price <= 0) continue;
        stmt.run(
          String(r.keyword || '').trim(),
          String(r.category || 'general').trim(),
          String(r.platform || 'PTT 硬體版').trim(),
          String(r.productName || r.name || '').trim(),
          price,
          r.isSold ? 1 : 0,
          r.postedAt || null,
          url,
          nowIso
        );
        inserted++;
      }
      stmt.finalize(() => resolve(inserted));
    });
  });
}
module.exports = {
  savePttPriceHistoryBatch,
  VALUATION_MARKET_WINDOW_DAYS,
  valuationSampleCatalog,
  initDatabase,
  runQuery,
  runQueryOne,
  runUpdate,
  getExchangeRate: HardwareCatalog.getExchangeRate,
  saveExchangeRate: HardwareCatalog.saveExchangeRate,
  HardwareCatalog,
  getValuationFormulaConfig,
  normalizeHardwareText,
  saveUsedPriceHistoryBatch,
  recordUsedPriceObservations,
  getUsedPriceHistoryByKeyword,
  getUsedAndSoldMarketSummary
};
