// Price references for the website's used price archive: verified sold rows with their dates, and the GPU and
// motherboard model list that recognises an exact card or board. Both are exported from the local sold database by
// scripts/used-sales/export-price-summary.js into data/used-sales-references.json, because the database and the
// image folders behind the model list only exist on the computer that keeps them. The file is read once and again
// when it changes; a missing or broken file leaves every price unjudged instead of breaking the archive.
const fs = require('node:fs');
const path = require('node:path');
const { buildReferenceIndex } = require('./used-price-archive');
const { matchScope } = require('../../scripts/used-sales/ptt-scope');

const REFERENCES_PATH = path.join(__dirname, '../../data/used-sales-references.json');

let cached = { file: null, mtimeMs: null, value: null };

const unavailable = reason => ({ references: null, skuOf: null, meta: { rows: 0, used: 0, scopeItems: 0, reason } });

function loadUsedPriceReferences(file = REFERENCES_PATH) {
  let mtimeMs;
  try {
    mtimeMs = fs.statSync(file).mtimeMs;
  } catch {
    return unavailable('missing');
  }
  if (cached.file === file && cached.mtimeMs === mtimeMs) return cached.value;
  let value;
  try {
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    const references = buildReferenceIndex(Array.isArray(data.rows) ? data.rows : []);
    const items = Array.isArray(data.scope?.items) ? data.scope.items : [];
    const scope = { items };
    // Only an exact, unique match names the SKU; anything else leaves the card or board unjudged.
    const skuOf = items.length ? (title, category) => {
      const match = matchScope(title, scope, category);
      return match.level === 'exact_alias' ? match.matches[0].canonical : null;
    } : null;
    value = { references, skuOf, meta: { ...references.meta, scopeItems: items.length, generatedAt: data.generatedAt || null } };
  } catch (error) {
    value = unavailable(`unreadable: ${error.message}`);
  }
  cached = { file, mtimeMs, value };
  return value;
}

module.exports = { loadUsedPriceReferences, REFERENCES_PATH };
