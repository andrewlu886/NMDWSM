// Baseline = rule B results scored by the committed website code (cpu-vision-head.js);
// B3 = current recognizer results scored by the current src/services/cpu-vision.js. Lists every changed answer.
const fs = require('fs');
const path = require('path');
const head = require('./cpu-vision-head');
const current = require('../../../../src/services/cpu-vision');

const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'b3-raw.json'), 'utf8'));
const site = (lib, analysis, result) => {
  const r = lib.buildCpuRecognition(analysis, result);
  return r?.status === 'verified' ? lib.cpuModel(r.model) : null;
};
const summary = {}, changes = [];
for (const row of rows) {
  const key = row.set === 'holdout4' && row.decision === 'borderline' ? 'holdout4-borderline' : row.set === 'distractor' ? 'distractor' : row.set;
  const before = site(head, row.analysis, row.baselineResult), after = site(current, row.analysis, row.result);
  const s = summary[key] ||= { n: 0, before: { correct: 0, wrong: 0 }, after: { correct: 0, wrong: 0 } };
  s.n++;
  if (before) s.before[before === row.truth ? 'correct' : 'wrong']++;
  if (after) s.after[after === row.truth ? 'correct' : 'wrong']++;
  if (before !== after) changes.push({ set: key, id: row.id, truth: row.truth, before, after, reasonAfter: row.result.reason, region: row.result.selectedRegionId });
}
fs.writeFileSync(path.join(__dirname, 'compare.json'), JSON.stringify({ summary, changes }, null, 1));
console.log(JSON.stringify(summary));
for (const c of changes) console.log(JSON.stringify(c));
