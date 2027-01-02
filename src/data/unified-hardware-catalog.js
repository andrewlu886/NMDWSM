const unifiedCatalogModels = require('./unified-catalog-models.json');

const normalize = (value) => String(value || '')
  .normalize('NFKC')
  .toUpperCase()
  .replace(/[^\p{L}\p{N}]/gu, '');

// 決策 2A：66 款晶片／晶片組級概括型號於估價選單軟隱藏（is_selectable = 0），
// 但保留於資料庫供既有公式、基準參考價與冷啟動代理使用。
const SOFT_HIDDEN_GENERIC_MODELS = [
  // NVIDIA 晶片級 GPU（25 款）
  ['gpu', 'RTX 3050'],
  ['gpu', 'RTX 3060 12GB'],
  ['gpu', 'RTX 3060 Ti'],
  ['gpu', 'RTX 3070'],
  ['gpu', 'RTX 3070 Ti'],
  ['gpu', 'RTX 3080'],
  ['gpu', 'RTX 3080 Ti'],
  ['gpu', 'RTX 3090'],
  ['gpu', 'RTX 3090 Ti'],
  ['gpu', 'RTX 4060'],
  ['gpu', 'RTX 4060 Ti'],
  ['gpu', 'RTX 4070'],
  ['gpu', 'RTX 4070 Super'],
  ['gpu', 'RTX 4070 Ti'],
  ['gpu', 'RTX 4070 Ti Super'],
  ['gpu', 'RTX 4080'],
  ['gpu', 'RTX 4080 Super'],
  ['gpu', 'RTX 4090'],
  ['gpu', 'RTX 5050'],
  ['gpu', 'RTX 5060'],
  ['gpu', 'RTX 5060 Ti'],
  ['gpu', 'RTX 5070'],
  ['gpu', 'RTX 5070 Ti'],
  ['gpu', 'RTX 5080'],
  ['gpu', 'RTX 5090'],
  // AMD 晶片級 GPU（25 款）
  ['gpu', 'RX 580'],
  ['gpu', 'RX 5600 XT'],
  ['gpu', 'RX 5700'],
  ['gpu', 'RX 5700 XT'],
  ['gpu', 'RX 6500 XT'],
  ['gpu', 'RX 6600'],
  ['gpu', 'RX 6600 XT'],
  ['gpu', 'RX 6650 XT'],
  ['gpu', 'RX 6700 XT'],
  ['gpu', 'RX 6750 XT'],
  ['gpu', 'RX 6800'],
  ['gpu', 'RX 6800 XT'],
  ['gpu', 'RX 6900 XT'],
  ['gpu', 'RX 6950 XT'],
  ['gpu', 'RX 7600'],
  ['gpu', 'RX 7600 XT'],
  ['gpu', 'RX 7700 XT'],
  ['gpu', 'RX 7800 XT'],
  ['gpu', 'RX 7900 GRE'],
  ['gpu', 'RX 7900 XT'],
  ['gpu', 'RX 7900 XTX'],
  ['gpu', 'RX 9060'],
  ['gpu', 'RX 9060 XT'],
  ['gpu', 'RX 9070'],
  ['gpu', 'RX 9070 XT'],
  // 主機板晶片組級概括型號（16 款）
  ['motherboard', 'AMD AM4 A520'],
  ['motherboard', 'AMD AM4 B450'],
  ['motherboard', 'AMD AM4 B550'],
  ['motherboard', 'AMD AM4 X570'],
  ['motherboard', 'AMD AM5 A620'],
  ['motherboard', 'AMD AM5 B650'],
  ['motherboard', 'AMD AM5 B650E'],
  ['motherboard', 'AMD AM5 B850'],
  ['motherboard', 'AMD AM5 X670'],
  ['motherboard', 'AMD AM5 X670E'],
  ['motherboard', 'AMD AM5 X870'],
  ['motherboard', 'AMD AM5 X870E'],
  ['motherboard', 'Intel LGA1700 H610'],
  ['motherboard', 'Intel LGA1700 B760'],
  ['motherboard', 'Intel LGA1700 Z690'],
  ['motherboard', 'Intel LGA1700 Z790']
];

// 名稱未標 DDR 世代，且庫內已有明確標示世代版本的重複主機板，同樣只從選單隱藏。
const SOFT_HIDDEN_DUPLICATE_MODELS = [
  ['motherboard', 'ASUS PRIME H610I-PLUS-CSM'],
  ['motherboard', 'ASUS PRIME H610M-E-CSM'],
  ['motherboard', 'ASUS PRIME H610M-K-CSM'],
  ['motherboard', 'MSI PRO H610M-S']
];

const RM5NRW_OLD_MODEL = 'Trident Z5 RGB White 64GB (2x32GB) DDR5-6000 CL36 F5-6000J3636F32GX2-RM5NRW';
const RM5NRW_NEW_MODEL = 'Ripjaws M5 Neo RGB White 64GB (2x32GB) DDR5-6000 CL36 F5-6000J3636F32GX2-RM5NRW';

async function fixRm5nrwDisplayName(runUpdate, runQueryOne) {
  const oldFull = `G.SKILL ${RM5NRW_OLD_MODEL}`;
  const newFull = `G.SKILL ${RM5NRW_NEW_MODEL}`;
  const oldNorm = normalize(oldFull);
  const newNorm = normalize(newFull);

  const oldRow = await runQueryOne(
    'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
    ['ram', oldNorm]
  );
  const newRow = await runQueryOne(
    'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
    ['ram', newNorm]
  );

  if (oldRow && !newRow) {
    await runUpdate(
      'UPDATE hardware_models SET canonical_model = ?, normalized_model = ? WHERE id = ?',
      [newFull, newNorm, oldRow.id]
    );
    await runUpdate(
      'INSERT OR IGNORE INTO hardware_model_aliases (hardware_model_id, alias, normalized_alias) VALUES (?, ?, ?)',
      [oldRow.id, RM5NRW_NEW_MODEL, normalize(RM5NRW_NEW_MODEL)]
    );
    await runUpdate(
      'INSERT OR IGNORE INTO hardware_model_aliases (hardware_model_id, alias, normalized_alias) VALUES (?, ?, ?)',
      [oldRow.id, `芝奇 ${RM5NRW_NEW_MODEL}`, normalize(`芝奇 ${RM5NRW_NEW_MODEL}`)]
    );
    await runUpdate(
      'INSERT OR IGNORE INTO hardware_model_aliases (hardware_model_id, alias, normalized_alias) VALUES (?, ?, ?)',
      [oldRow.id, 'F5-6000J3636F32GX2-RM5NRW', normalize('F5-6000J3636F32GX2-RM5NRW')]
    );
  } else if (oldRow && newRow && oldRow.id !== newRow.id) {
    await runUpdate('DELETE FROM hardware_models WHERE id = ?', [oldRow.id]);
  }

  const hasNewRef = await runQueryOne(
    `SELECT 1 AS found FROM hardware_reference_prices
     WHERE category = 'ram' AND brand = 'G.SKILL' AND model = ? AND offer_type = 'standalone'`,
    [RM5NRW_NEW_MODEL]
  );
  if (hasNewRef) {
    await runUpdate(
      `DELETE FROM hardware_reference_prices
       WHERE category = 'ram' AND brand = 'G.SKILL' AND model = ? AND offer_type = 'standalone'`,
      [RM5NRW_OLD_MODEL]
    );
  } else {
    await runUpdate(
      `UPDATE hardware_reference_prices SET model = ?
       WHERE category = 'ram' AND brand = 'G.SKILL' AND model = ? AND offer_type = 'standalone'`,
      [RM5NRW_NEW_MODEL, RM5NRW_OLD_MODEL]
    );
  }
}

async function seedUnifiedHardwareCatalog(runUpdate, runQueryOne) {
  await fixRm5nrwDisplayName(runUpdate, runQueryOne);

  for (const item of unifiedCatalogModels) {
    const normalizedModel = normalize(item.canonicalModel);
    await runUpdate(
      `INSERT INTO hardware_models
       (category, manufacturer, canonical_model, normalized_model, series, release_year, is_selectable)
       VALUES (?, ?, ?, ?, ?, ?, 1)
       ON CONFLICT(category, normalized_model) DO UPDATE SET
         release_year = COALESCE(hardware_models.release_year, excluded.release_year),
         is_selectable = 1`,
      [
        item.category,
        item.manufacturer,
        item.canonicalModel,
        normalizedModel,
        item.series,
        item.releaseYear ?? null
      ]
    );
    const model = await runQueryOne(
      'SELECT id FROM hardware_models WHERE category = ? AND normalized_model = ?',
      [item.category, normalizedModel]
    );
    if (!model) continue;

    for (const alias of item.aliases || []) {
      const normAlias = normalize(alias);
      if (!normAlias) continue;
      await runUpdate(
        `INSERT OR IGNORE INTO hardware_model_aliases
         (hardware_model_id, alias, normalized_alias) VALUES (?, ?, ?)`,
        [model.id, alias, normAlias]
      );
    }

    if (item.motherboardSpec) {
      await runUpdate(
        `INSERT OR IGNORE INTO hardware_motherboard_product_chipsets
         (hardware_model_id, platform, chipset) VALUES (?, ?, ?)`,
        [model.id, item.motherboardSpec.platform, item.motherboardSpec.chipset]
      );
    }

    if (item.gpuVariantSpec) {
      await runUpdate(
        `INSERT OR IGNORE INTO hardware_gpu_variant_specs
         (hardware_model_id, base_model, vram_gb) VALUES (?, ?, ?)`,
        [model.id, item.gpuVariantSpec.baseModel, item.gpuVariantSpec.vramGb]
      );
    }
  }

  for (const [category, canonicalModel] of [...SOFT_HIDDEN_GENERIC_MODELS, ...SOFT_HIDDEN_DUPLICATE_MODELS]) {
    await runUpdate(
      `UPDATE hardware_models SET is_selectable = 0
       WHERE category = ? AND normalized_model = ? AND is_selectable != 0`,
      [category, normalize(canonicalModel)]
    );
  }
}

module.exports = {
  SOFT_HIDDEN_GENERIC_MODELS,
  SOFT_HIDDEN_DUPLICATE_MODELS,
  unifiedCatalogModels,
  seedUnifiedHardwareCatalog
};
