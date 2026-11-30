// Score raw-final.json through the website's buildCpuRecognition (current src/services/cpu-vision.js).
// main: per image (core / borderline apart, kleinanzeigen / other, loose / boxed), per unitGroup on core images
// (a unit is correct if answered correctly and never wrong) and per-SKU macro coverage. Challenge strata: any verified
// answer is a failure; on challenge-borderline a correct answer is reported apart, not as a failure.
const fs = require('fs');
const path = require('path');
const site = require('../../../../src/services/cpu-vision');

const blank = () => ({ n: 0, answered: 0, correct: 0, wrong: 0 });
const wilson = (k, n, z = 1.96) => {
  if (!n) return null;
  const p = k / n, d = 1 + z * z / n, c = p + z * z / (2 * n), m = z * Math.sqrt(p * (1 - p) / n + z * z / (4 * n * n));
  return [+((c - m) / d).toFixed(3), +((c + m) / d).toFixed(3)];
};
const rows = JSON.parse(fs.readFileSync(path.join(__dirname, 'raw-final.json'), 'utf8'));
const images = {}, groups = {}, skus = {}, wrong = [], answeredChallenge = [], perImage = [];
for (const row of rows) {
  const recognition = site.buildCpuRecognition(row.analysis, row.result);
  const answer = recognition?.status === 'verified' ? site.cpuModel(recognition.model) : null;
  perImage.push({ id: row.id, bucket: row.bucket, truth: row.truth, answer, status: recognition?.status || null, reason: row.result?.reason });
  if (row.stratum !== 'main') {
    const s = images[row.bucket] ||= blank();
    s.n++;
    if (!answer) continue;
    s.answered++;
    if (row.bucket === 'challenge-borderline' && row.visualLabel && answer === site.cpuModel(row.visualLabel)) s.correct++;
    else { s.wrong++; answeredChallenge.push({ id: row.id, bucket: row.bucket, visual: row.visualLabel, answer }); }
    continue;
  }
  const keys = row.bucket === 'main-borderline' ? ['main:borderline'] : ['main:core', `main:core:${row.source}`, `main:core:${row.category}`];
  for (const key of keys) {
    const s = images[key] ||= blank();
    s.n++;
    if (answer) { s.answered++; s[answer === row.truth ? 'correct' : 'wrong']++; }
  }
  if (answer && answer !== row.truth) wrong.push({ id: row.id, truth: row.truth, answer, bucket: row.bucket });
  if (row.bucket !== 'main-core') continue;
  const g = groups[row.unitGroup] ||= { answered: false, wrong: false };
  if (answer) { g.answered = true; if (answer !== row.truth) g.wrong = true; }
  const k = skus[row.truth] ||= { n: 0, correct: 0 };
  k.n++; if (answer === row.truth) k.correct++;
}
const core = images['main:core'];
const v = Object.values(groups), sv = Object.values(skus);
const report = {
  images, coreHitRate: +(core.correct / core.n).toFixed(3), coreHitRate95: wilson(core.correct, core.n),
  coreAnsweredPrecision: core.answered ? +(core.correct / core.answered).toFixed(3) : null,
  units: { units: v.length, answered: v.filter(g => g.answered).length, correct: v.filter(g => g.answered && !g.wrong).length, wrong: v.filter(g => g.wrong).length },
  skuMacro: { skus: sv.length, macroCoverage: +(sv.reduce((a, k) => a + k.correct / k.n, 0) / sv.length).toFixed(3), skusWithAnyCorrect: sv.filter(k => k.correct).length },
  wrong, answeredChallenge };
fs.writeFileSync(path.join(__dirname, 'site-results.json'), JSON.stringify({ report, perImage }, null, 1));
console.log(JSON.stringify(report, null, 1));
