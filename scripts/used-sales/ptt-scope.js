// PTT scope comes only from the user's image folders. No model inference or fuzzy SKU replacement.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const ROOTS = { cpu: 'C:/Users/leo20/Desktop/cpu訓練', coolpc: 'C:/Users/leo20/Desktop/CoolPC圖片' };
const BRAND = { '華碩': 'ASUS', '華擎': 'ASROCK', '技嘉': 'GIGABYTE', '微星': 'MSI', '金士頓': 'KINGSTON', '威剛': 'ADATA', '芝奇': 'GSKILL', '十銓': 'TEAM', '美光': 'CRUCIAL', '科賦': 'KLEVV', '海盜船': 'CORSAIR', '博帝': 'PATRIOT', '英特爾': 'INTEL', '超微': 'AMD' };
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
        const tail = name.replace(/^(?:asus|asrock|gigabyte|msi|adata|kingston|g\.skill|team|crucial|corsair|klevv|patriot|zotac|inno3d|palit|pny)\s+/i, '');
        aliases.push(norm(tail));
        if (cat === 'ram') for (const part of name.match(/[a-z0-9]+(?:-[a-z0-9]+)+/gi) || []) {
          if (/^(?:F[45]-|CM[HKSTW]|KF\d|AX[45]U|AD[45]U|CT\d|CP\d|FF\d|FL\d)/i.test(part)) aliases.push(norm(part));
        }
        items.push({ category: cat, canonical: name, group, folder: path.join(ROOTS.coolpc, folder, group, name), aliases });
      }
    }
  }
  const unique = [...new Map(items.map(x => [x.category + ':' + norm(x.canonical), x])).values()];
  for (const x of unique) { x.key = x.category + ':' + norm(x.canonical); x.aliases = [...new Set(x.aliases)].filter(a => a.length >= 4); }
  const data = { version: 1, createdAt: new Date().toISOString(), roots: ROOTS, items: unique };
  data.sha256 = crypto.createHash('sha256').update(JSON.stringify(unique)).digest('hex');
  return data;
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
  for (const item of scope.items) for (const alias of item.aliases) {
    if (item.category === 'cpu' || category && item.category !== category) continue;
    const at = text.indexOf(alias); if (at < 0) continue;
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
