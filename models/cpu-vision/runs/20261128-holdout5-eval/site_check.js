// Score raw-b.json and raw-b3.json through the website's buildCpuRecognition: rule B with the committed site code
// (rule-b3/cpu-vision-head.js), B3 with the current src/services/cpu-vision.js.
// main: per image (core / borderline apart, kleinanzeigen / other) and per unitGroup on core images
// (a group is correct if answered correctly and never wrong). Challenge strata: any verified answer is a failure.
const fs = require('fs');
const path = require('path');
const libs = { b: require('../20261128-rule-b3/cpu-vision-head'), b3: require('../../../../src/services/cpu-vision') };

const blank = () => ({ n: 0, answered: 0, correct: 0, wrong: 0 });
const report = {}, perImage = {};
for (const rule of ['b', 'b3']) {
  const lib = libs[rule];
  const rows = JSON.parse(fs.readFileSync(path.join(__dirname, `raw-${rule}.json`), 'utf8'));
  const images = {}, groups = {}, wrong = [], answeredChallenge = [];
  for (const row of rows) {
    const recognition = lib.buildCpuRecognition(row.analysis, row.result);
    const site = recognition?.status === 'verified' ? lib.cpuModel(recognition.model) : null;
    (perImage[row.id] ||= { id: row.id, stratum: row.stratum, bucket: row.bucket, truth: row.truth })[rule] = site;
    perImage[row.id][`${rule}Status`] = recognition?.status || null;
    if (row.stratum !== 'main') {
      const s = images[`challenge:${row.stratum}`] ||= blank();
      s.n++;
      if (site) { s.answered++; s.wrong++; answeredChallenge.push({ id: row.id, stratum: row.stratum, visual: row.visualLabel, site }); }
      continue;
    }
    const keys = row.bucket === 'main-borderline' ? ['main:borderline'] : ['main:core', `main:core:${row.source}`, `main:core:${row.category}`];
    for (const key of keys) {
      const s = images[key] ||= blank();
      s.n++;
      if (site) { s.answered++; s[site === row.truth ? 'correct' : 'wrong']++; }
    }
    if (site && site !== row.truth) wrong.push({ id: row.id, truth: row.truth, site, bucket: row.bucket });
    if (row.bucket !== 'main-core') continue;
    const g = groups[row.unitGroup] ||= { answered: false, wrong: false };
    if (site) { g.answered = true; if (site !== row.truth) g.wrong = true; }
  }
  const v = Object.values(groups);
  report[rule] = { images, units: { units: v.length, answered: v.filter(g => g.answered).length,
    correct: v.filter(g => g.answered && !g.wrong).length, wrong: v.filter(g => g.wrong).length }, wrong, answeredChallenge };
}
const changes = Object.values(perImage).filter(r => r.b !== r.b3);
fs.writeFileSync(path.join(__dirname, 'site-results.json'), JSON.stringify({ report, changes, perImage: Object.values(perImage) }, null, 1));
console.log(JSON.stringify({ report, changes }, null, 1));
