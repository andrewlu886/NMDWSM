// Score baseline (rule B) and B2 results through the website's buildCpuRecognition and list every changed answer.
const fs = require('fs');
const path = require('path');
const { buildCpuRecognition, cpuModel } = require('../../../../src/services/cpu-vision');

const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'b2-raw.json'), 'utf8'));
const site = (analysis, result) => {
  const r = buildCpuRecognition(analysis, result);
  return r?.status === 'verified' ? cpuModel(r.model) : null;
};
const summary = {}, changes = [];
for (const row of rows) {
  const key = row.set === 'holdout4' && row.decision === 'borderline' ? 'holdout4-borderline' : row.set === 'distractor' ? 'distractor' : row.set;
  const before = site(row.analysis, row.baselineResult), after = site(row.analysis, row.result);
  const s = summary[key] ||= { n: 0, before: { correct: 0, wrong: 0 }, after: { correct: 0, wrong: 0 } };
  s.n++;
  if (before) s.before[before === row.truth ? 'correct' : 'wrong']++;
  if (after) s.after[after === row.truth ? 'correct' : 'wrong']++;
  if (before !== after) changes.push({ set: key, id: row.id, truth: row.truth, before, after, reasonBefore: row.baselineResult.reason, reasonAfter: row.result.reason });
}
fs.writeFileSync(path.join(__dirname, 'compare.json'), JSON.stringify({ summary, changes }, null, 1));
console.log(JSON.stringify(summary, null, 1));
for (const c of changes) console.log(JSON.stringify(c));
