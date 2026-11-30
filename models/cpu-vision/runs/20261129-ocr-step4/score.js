// Score raw-VARIANT-*.json against raw-BASE-*.json (default: shipped policy), both through the website
// buildCpuRecognition. Truth-less rows (holdout5/holdout6 challenge) count any answer as wrong.  usage: score.js VARIANT [BASE]
const fs = require('fs'), path = require('path');
const site = require('../../../../src/services/cpu-vision');
const [variant, baseName = 'default'] = process.argv.slice(2);
const load = v => fs.readdirSync(__dirname).filter(f => f.startsWith(`raw-${v}-`)).flatMap(f => JSON.parse(fs.readFileSync(path.join(__dirname, f), 'utf8')));
const answer = row => { const r = site.buildCpuRecognition(row.analysis, row.result); return r?.status === 'verified' ? site.cpuModel(r.model) : null; };
const key = row => row.set === 'holdout4' && row.decision === 'borderline' ? 'holdout4-borderline' : row.set === 'holdout5:main' ? `holdout5:${row.bucket}` : row.set;
const truthOf = row => (row.set.startsWith('holdout5:') && row.set !== 'holdout5:main') || (row.set.startsWith('holdout6:') && !row.set.startsWith('holdout6:main')) ? null : row.truth;
const base = Object.fromEntries(load(baseName).map(r => [r.id + '|' + r.set, r]));
const rows = load(variant);
const summary = {}, changes = []; let tb = 0, tv = 0;
for (const row of rows) {
  const b = base[row.id + '|' + row.set], truth = truthOf(row), before = answer(b), after = answer(row), k = key(row);
  tb += b.seconds || 0; tv += row.seconds || 0;
  const s = summary[k] ||= { n: 0, [baseName]: [0, 0], [variant]: [0, 0] };
  s.n++;
  if (before) s[baseName][truth && before === truth ? 0 : 1]++;
  if (after) s[variant][truth && after === truth ? 0 : 1]++;
  if (before !== after) changes.push({ set: k, id: row.id, truth, before, after, reason: row.result.reason, rotation: row.result.rotationRetryDegrees });
}
fs.writeFileSync(path.join(__dirname, `score-${variant}-vs-${baseName}.json`), JSON.stringify({ rows: rows.length, summary, changes }, null, 1));
console.log(rows.length, JSON.stringify(summary));
console.log('lost', changes.filter(c => c.before && c.before === c.truth).length, 'newWrong', changes.filter(c => c.after && c.after !== c.truth).length,
  'gained', changes.filter(c => c.after && c.after === c.truth).length, `seconds ${baseName}`, tb.toFixed(0), `seconds ${variant}`, tv.toFixed(0));
