// Score raw-VARIANT-*.json through the current website buildCpuRecognition, against B4b (rule-b4b/b4-raw.json).
// holdout5 challenge rows have no truth: any verified answer is wrong. Prints per-set correct/wrong and changes.
const fs = require('fs'), path = require('path');
const site = require('../../../../src/services/cpu-vision');
const variant = process.argv[2];
const answer = row => { const r = site.buildCpuRecognition(row.analysis, row.result); return r?.status === 'verified' ? site.cpuModel(r.model) : null; };
const key = row => row.set === 'holdout4' && row.decision === 'borderline' ? 'holdout4-borderline' : row.set === 'holdout5:main' ? `holdout5:${row.bucket}` : row.set;
const base = Object.fromEntries(JSON.parse(fs.readFileSync(path.join(__dirname, '../20261129-rule-b4b/b4-raw.json'), 'utf8')).map(r => [r.id + '|' + r.set, r]));
const rows = fs.readdirSync(__dirname).filter(f => f.startsWith(`raw-${variant}-`)).flatMap(f => JSON.parse(fs.readFileSync(path.join(__dirname, f), 'utf8')));
const summary = {}, changes = [];
for (const row of rows) {
  const b = base[row.id + '|' + row.set], truth = row.set.startsWith('holdout5:') && row.set !== 'holdout5:main' ? null : row.truth;
  const before = answer(b), after = answer(row), k = key(row);
  const s = summary[k] ||= { n: 0, b4b: [0, 0], [variant]: [0, 0] };
  s.n++;
  if (before) s.b4b[truth && before === truth ? 0 : 1]++;
  if (after) s[variant][truth && after === truth ? 0 : 1]++;
  if (before !== after) changes.push({ set: k, id: row.id, truth, before, after, reason: row.result.reason });
}
fs.writeFileSync(path.join(__dirname, `score-${variant}.json`), JSON.stringify({ rows: rows.length, summary, changes }, null, 1));
console.log(rows.length, JSON.stringify(summary));
console.log('lost', changes.filter(c => c.before && c.before === c.truth).length, 'newWrong', changes.filter(c => c.after && c.after !== c.truth).length, 'gained', changes.filter(c => c.after && c.after === c.truth).length);
