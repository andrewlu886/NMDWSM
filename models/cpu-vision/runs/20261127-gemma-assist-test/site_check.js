// Feed live-results.json (rule B recognizer + cached Gemma) through the website's own buildCpuRecognition,
// which adds the candidate/conflict handling the Python port does not model.
const fs = require('fs');
const path = require('path');
const { buildCpuRecognition, cpuModel } = require('../../../../src/services/cpu-vision');

const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'live-results.json'), 'utf8'));
const summary = {};
const diffs = [];
for (const row of rows) {
  const group = row.set === 'fixedComparisonTest' ? row.set : `blind-${row.class}`;
  const recognition = buildCpuRecognition(row.analysis, row.result);
  const site = recognition?.status === 'verified' ? cpuModel(recognition.model) : null;
  const s = summary[group] ||= { n: 0, answered: 0, correct: 0, wrong: 0, conflict: 0, candidate: 0, unreadable: 0, notCpu: 0 };
  s.n++;
  if (!recognition) s.notCpu++;
  else if (recognition.status !== 'verified') s[recognition.status]++;
  if (site) { s.answered++; s[site === row.truth ? 'correct' : 'wrong']++; }
  if (site !== row.pyVerdict) diffs.push({ group, file: path.basename(row.path), truth: row.truth, python: row.pyVerdict, site, status: recognition?.status, candidates: recognition?.candidates });
}
fs.writeFileSync(path.join(__dirname, 'site-check-summary.json'), JSON.stringify({ summary, diffs }, null, 1));
console.log(JSON.stringify(summary, null, 1));
console.log('python vs site differences', diffs.length);
for (const d of diffs) console.log(JSON.stringify(d));
