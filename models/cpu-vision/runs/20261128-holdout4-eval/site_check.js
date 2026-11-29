// Score raw-results.json through the website's own buildCpuRecognition.
// holdout4: per image and per unitGroup (a group counts once: correct if any image is answered correctly and none wrong),
// split by source and with the borderline item listed apart. Distractors are scored separately.
const fs = require('fs');
const path = require('path');
const { buildCpuRecognition, cpuModel } = require('../../../../src/services/cpu-vision');

const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'raw-results.json'), 'utf8'));
const blank = () => ({ n: 0, answered: 0, correct: 0, wrong: 0, conflict: 0, candidate: 0, unreadable: 0, notCpu: 0 });
const images = {}, groups = {}, wrong = [], answeredDistractors = [];
const tally = (key, row, site, status) => {
  const s = images[key] ||= blank();
  s.n++;
  if (!status) s.notCpu++;
  else if (status !== 'verified') s[status] = (s[status] || 0) + 1;
  if (site) { s.answered++; s[site === row.truth ? 'correct' : 'wrong']++; }
};
for (const row of rows) {
  const recognition = buildCpuRecognition(row.analysis, row.result);
  const site = recognition?.status === 'verified' ? cpuModel(recognition.model) : null;
  row.site = site; row.status = recognition?.status || null;
  if (row.set === 'distractor') {
    tally(`distractor:${row.kind}`, row, site, row.status);
    if (site) answeredDistractors.push({ id: row.id, truth: row.truth, site, file: path.basename(row.path) });
    continue;
  }
  const scope = row.decision === 'borderline' ? ['holdout4:borderline'] : ['holdout4:all', `holdout4:${row.source}`, `holdout4:${row.category}`];
  for (const key of scope) tally(key, row, site, row.status);
  if (site && site !== row.truth) wrong.push({ id: row.id, truth: row.truth, site, gemma: row.gemmaModel, file: path.basename(row.path) });
  if (row.decision === 'borderline') continue;
  for (const key of ['all', row.source]) {
    const g = (groups[key] ||= {})[row.unitGroup] ||= { answered: false, wrong: false };
    if (site) { g.answered = true; if (site !== row.truth) g.wrong = true; }
  }
}
const unitSummary = Object.fromEntries(Object.entries(groups).map(([k, gs]) => {
  const v = Object.values(gs);
  return [k, { units: v.length, answered: v.filter(g => g.answered).length, correct: v.filter(g => g.answered && !g.wrong).length, wrong: v.filter(g => g.wrong).length }];
}));
const report = { images, units: unitSummary, wrong, answeredDistractors,
  holdout4Rows: rows.filter(r => r.set === 'holdout4').map(r => ({ id: r.id, truth: r.truth, site: r.site, status: r.status, gemma: r.gemmaModel, py: r.pyVerdict, source: r.source })) };
fs.writeFileSync(path.join(__dirname, 'site-results.json'), JSON.stringify(report, null, 1));
console.log(JSON.stringify({ images, units: unitSummary, wrong, answeredDistractors }, null, 1));
