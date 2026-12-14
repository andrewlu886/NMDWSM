// PTT scope combines the user's image folders with homepage hardware_reference_prices models
// so homepage-listed models are never missed by collectors. No fuzzy SKU replacement.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const ROOTS = { cpu: 'C:/Users/leo20/Desktop/cpu訓練', coolpc: 'C:/Users/leo20/Desktop/CoolPC圖片' };
const REF_DB_PATH = path.resolve(__dirname, '../../public/nmdwsm.db');
const BRAND = { '華碩': 'ASUS', '華擎': 'ASROCK', '技嘉': 'GIGABYTE', '微星': 'MSI', '金士頓': 'KINGSTON', '威剛': 'ADATA', '芝奇': 'GSKILL', '十銓': 'TEAM', '美光': 'CRUCIAL', '科賦': 'KLEVV', '海盜船': 'CORSAIR', '博帝': 'PATRIOT', '英特爾': 'INTEL', '超微': 'AMD', '撼訊': 'POWERCOLOR', '藍寶石': 'SAPPHIRE', '艾維克': 'EVGA', '宏碁': 'ACER' };
const BRAND_PREFIX_RE = /^(?:asus|asrock|gigabyte|msi|adata|kingston|g\.skill|team|crucial|corsair|klevv|patriot|zotac|inno3d|palit|pny|evga|acer|powercolor|sapphire|amd|intel)\s+/i;
const RAM_PART_RE = /^(?:F[45]-|CM[HKPSTW]|KF\d|AX[45]U|AD[45]U|CT\d|CP\d|FF\d|FL\d)/i;
// Reviewed seller spellings of the same SKU in another word order (scope key -> alias -> text that rules the alias out, or null).
const EXTRA_ALIASES = {
  'gpu:POWERCOLORRX9060XT16GAREAPER': { REAPERRX9060XT16GA: null },
  'gpu:MSIRTX508016GGAMINGTRIOOC': { RTX5080GAMINGTRIOOC16: 'WHITE' },
  'motherboard:MSIPROB760MEDDR4': { PROB760MED4: null }
};
function norm(s) {
  let value = String(s || '').normalize('NFKC').toUpperCase();
  for (const [a, b] of Object.entries(BRAND)) value = value.replaceAll(a, b);
  return value.replace(/[^A-Z0-9]/g, '');
}
function dirs(p) { return fs.readdirSync(p, { withFileTypes: true }).filter(d => d.isDirectory()).map(d => d.name); }
function cpuAlias(name) {
  const intel = name.match(/i([3579])[-\s]*(\d{4,5}[A-Z]*)/i);
  if (intel) return [`i${intel[1]}${intel[2]}`, intel[2]];
  const ultra = name.match(/Ultra\s*([579])\s*(\d{3}[A-Z]*(?:\s*Plus)?)/i);
  if (ultra) return [`ULTRA${ultra[1]}${ultra[2]}`, ultra[2]];
  const amd = name.match(/(?:R|Ryzen\s*)([3579])[-\s]*(\d{4}[A-Z0-9]*(?:\s*PRO)?)/i);
  if (amd) return [`R${amd[1]}${amd[2]}`, `RYZEN${amd[1]}${amd[2]}`, amd[2]];
  return [name];
}
function buildScope() {
  const items = [];
  for (const name of dirs(ROOTS.cpu)) {
    if (!/^(?:i[3579]-|R[3579][ -]|Ultra\s*[579])/i.test(name)) continue;
    items.push({ category: 'cpu', canonical: name, folder: path.join(ROOTS.cpu, name), aliases: cpuAlias(name).map(norm) });
  }
  for (const [cat, folder] of [['gpu', 'gpu'], ['motherboard', 'mb'], ['ram', 'ram']]) {
    for (const group of dirs(path.join(ROOTS.coolpc, folder))) {
      for (const name of dirs(path.join(ROOTS.coolpc, folder, group))) {
        const aliases = [norm(name)];
        const tail = name.replace(BRAND_PREFIX_RE, '');
        aliases.push(norm(tail));
        if (cat === 'ram') for (const part of name.match(/[a-z0-9]+(?:-[a-z0-9]+)+|[a-z]{2,4}\d[a-z0-9]{8,}/gi) || []) {
          if (RAM_PART_RE.test(part)) aliases.push(norm(part));
        }
        items.push({ category: cat, canonical: name, group, folder: path.join(ROOTS.coolpc, folder, group, name), aliases });
      }
    }
  }
  const unique = [...new Map(items.map(x => [x.category + ':' + norm(x.canonical), x])).values()];
  for (const x of unique) { x.key = x.category + ':' + norm(x.canonical); x.aliases = [...new Set(x.aliases)].filter(a => a.length >= 4); }
  appendHomepageReferenceModels(unique);
  for (const x of unique) for (const [alias, guard] of Object.entries(EXTRA_ALIASES[x.key] || {})) {
    x.aliases.push(alias);
    if (guard) (x.aliasGuards ||= {})[alias] = guard;
  }
  const data = { version: 2, createdAt: new Date().toISOString(), roots: ROOTS, referenceDb: REF_DB_PATH, items: unique };
  data.sha256 = crypto.createHash('sha256').update(JSON.stringify(unique)).digest('hex');
  return data;
}

function inferGroup(cat, name) {
  if (cat === 'gpu') {
    const m = name.match(/\b((?:RTX|GTX|RX)\s*\d{4}(?:\s*(?:TI\s*SUPER|SUPER|TI|XT|XTX))?)\b/i);
    return m ? m[1].replace(/\s+/g, ' ').replace(/(RTX|GTX|RX)(\d)/i, '$1 $2').toLowerCase() : 'gpu';
  }
  if (cat === 'ram') {
    const m = name.match(/\b(DDR[45][-\s]*\d{4})\b/i);
    return m ? m[1].replace(/\s+/g, '-').toLowerCase() : 'ddr5';
  }
  if (cat === 'motherboard') {
    const m = name.match(/\b([ABHQXZ]\d{3}[A-Z]?)\b/i);
    return m ? m[1].toLowerCase() : 'mb';
  }
  return cat;
}

function appendHomepageReferenceModels(unique) {
  if (!fs.existsSync(REF_DB_PATH)) return;
  let rows = [];
  try {
    const { DatabaseSync } = require('node:sqlite');
    const db = new DatabaseSync(REF_DB_PATH, { readOnly: true });
    try {
      rows = db.prepare(
        "SELECT DISTINCT LOWER(category) AS category, brand, model FROM hardware_reference_prices WHERE price_ntd > 0 AND offer_type = 'standalone' ORDER BY category, brand, model"
      ).all();
    } finally {
      db.close();
    }
  } catch {
    return;
  }
  const existingKeys = new Set(unique.map(x => x.key));
  const tempScope = { items: unique };
  for (const row of rows) {
    const cat = row.category;
    if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(cat)) continue;
    const brand = String(row.brand || '').trim();
    const model = String(row.model || '').trim();
    const fullName = brand && !model.toLowerCase().startsWith(brand.toLowerCase()) ? `${brand} ${model}` : model;
    const m1 = matchScope(fullName, tempScope, cat);
    const m2 = m1.level === 'exact_alias' ? m1 : matchScope(model, tempScope, cat);
    if (m2.level === 'exact_alias') continue;
    const canonical = fullName.toLowerCase();
    const key = `${cat}:${norm(canonical)}`;
    if (existingKeys.has(key)) continue;
    const aliases = cat === 'cpu' ? cpuAlias(fullName).map(norm) : [norm(fullName), norm(model)];
    if (cat !== 'cpu') {
      const tail = fullName.replace(BRAND_PREFIX_RE, '');
      aliases.push(norm(tail));
      if (cat === 'ram') {
        for (const part of fullName.match(/[a-z0-9]+(?:-[a-z0-9]+)+|[a-z]{2,4}\d[a-z0-9]{8,}/gi) || []) {
          if (RAM_PART_RE.test(part)) aliases.push(norm(part));
        }
      }
    }
    const cleanAliases = [...new Set(aliases)].filter(a => a.length >= 4);
    const entry = {
      category: cat,
      canonical,
      group: inferGroup(cat, fullName),
      folder: null,
      source: 'homepage_reference',
      aliases: cleanAliases,
      key
    };
    unique.push(entry);
    existingKeys.add(key);
  }
}
function matchScope(name, scope, category) {
  const text = norm(name);
  if (!category || category === 'cpu') {
    const nameText = String(name).normalize('NFKC').toUpperCase();
    const explicit = [...nameText.matchAll(/(?<![A-Z0-9])((?:I[3579]|R[3579]|RYZEN\s*[3579]|ULTRA\s*[579])[-\s]*\d{3,5}[A-Z0-9]*(?:\s*PLUS)?)(?![A-Z0-9])/g)].map(m => norm(m[1]));
    const bare = [...nameText.matchAll(/(?:^|\n)\s*(?:(?:CPU|處理器|INTEL|AMD|散片)[:：\s]*)*(\d{4,5}[A-Z0-9]*(?:\s*PLUS)?)(?![A-Z0-9])/g)].map(m => norm(m[1]));
    const intel = /\bINTEL\b/.test(nameText) && !/\bAMD\b/.test(nameText);
    const amd = /\bAMD\b/.test(nameText) && !/\bINTEL\b/.test(nameText);
    const cpuHits = scope.items.filter(item => {
      if (item.category !== 'cpu') return false;
      if (explicit.length) return item.aliases.some(alias => explicit.includes(alias));
      if (intel && !/^I[3579]|^ULTRA/.test(norm(item.canonical))) return false;
      if (amd && !/^R[3579]/.test(norm(item.canonical))) return false;
      return item.aliases.some(alias => /^\d/.test(alias) && bare.includes(alias));
    });
    if (cpuHits.length) return { level: cpuHits.length === 1 ? 'exact_alias' : 'ambiguous', matches: cpuHits };
  }
  const hits = [];
  const rawUpper = String(name || '').normalize('NFKC').toUpperCase();
  const SPECIAL_ZH_RE = /刺客教條|特仕版|聯名版|限定版|週年版/g;
  for (const item of scope.items) for (const alias of item.aliases) {
    if (item.category === 'cpu' || category && item.category !== category) continue;
    const specialTags = String(item.canonical || '').match(SPECIAL_ZH_RE);
    if (specialTags && specialTags.some(tag => !rawUpper.includes(tag))) continue;
    const at = text.indexOf(alias); if (at < 0) continue;
    if (item.aliasGuards?.[alias] && text.includes(item.aliasGuards[alias])) continue;
    const after = text.slice(at + alias.length);
    // Variants matter even when the more specific model does not appear in the folder.
    if (/^(?:WIFI|TI(?:SUPER)?|SUPER|V[2-9]\d?|REV[0-9]|OC\d|DDR[45]|D[45]|(?:8|12|16|24)G)/.test(after)) continue;
    if (/^\d/.test(alias) && /\d/.test(text[at - 1] || '')) continue;
    hits.push({ item, length: alias.length });
  }
  const best = Math.max(0, ...hits.map(h => h.length));
  const candidates = [...new Map(hits.filter(h => h.length === best).map(h => [h.item.key, h.item])).values()];
  if (candidates.length === 1) return { level: 'exact_alias', matches: candidates };
  return { level: candidates.length ? 'ambiguous' : 'unmatched', matches: candidates };
}
module.exports = { buildScope, matchScope, norm };
