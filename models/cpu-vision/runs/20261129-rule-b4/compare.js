// B3 vs B4, both scored by the current src/services/cpu-vision.js (the website code is unchanged by B4).
// An answer is correct only when it equals the row's truth; holdout5 challenge rows have no truth, so any answer
// there is wrong. Legacy distractors keep their folder label as truth, as in rule-b3/compare.js.
const fs = require('fs');
const path = require('path');
const site = require('../../../../src/services/cpu-vision');

const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'b4-raw.json'), 'utf8'));
const answer = (analysis, result) => {
  const r = site.buildCpuRecognition(analysis, result);
  return r?.status === 'verified' ? site.cpuModel(r.model) : null;
};
const key = row => row.set === 'holdout4' && row.decision === 'borderline' ? 'holdout4-borderline'
  : row.set === 'holdout5:main' ? `holdout5:${row.bucket}` : row.set;
const summary = {}, changes = [];
for (const row of rows) {
  const k = key(row);
  const before = answer(row.analysis, row.before), after = answer(row.analysis, row.result);
  const s = summary[k] ||= { n: 0, before: { correct: 0, wrong: 0 }, after: { correct: 0, wrong: 0 } };
  s.n++;
  for (const [when, value] of [['before', before], ['after', after]]) {
    if (value) s[when][row.truth && value === row.truth ? 'correct' : 'wrong']++;
  }
  if (before !== after) changes.push({ set: k, id: row.id, truth: row.truth, before, after, reason: row.result.reason, region: row.result.selectedRegionId });
}
fs.writeFileSync(path.join(__dirname, 'compare.json'), JSON.stringify({ summary, changes }, null, 1));
console.log(JSON.stringify(summary, null, 1));
for (const c of changes) console.log(JSON.stringify(c));
