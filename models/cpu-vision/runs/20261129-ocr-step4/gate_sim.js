// Gated rotation retry, simulated exactly from raw-default and raw-<mode>: the retry runs only when Gemma calls the
// photo a CPU and the full-image OCR has a sideways box (h > 1.3 w) or mean confidence < 0.5; otherwise default.
const fs = require('fs'), path = require('path');
const site = require('../../../../src/services/cpu-vision');
const mode = process.argv[2] || 'rot';
const cap = Number(process.argv[3] || Infinity);  // skip the retry on photos with more full-image text boxes than this
const load = v => Object.fromEntries(fs.readdirSync(__dirname).filter(f => f.startsWith(`raw-${v}-`)).flatMap(f => JSON.parse(fs.readFileSync(path.join(__dirname, f), 'utf8'))).map(r => [r.id + '|' + r.set, r]));
const answer = row => { const r = site.buildCpuRecognition(row.analysis, row.result); return r?.status === 'verified' ? site.cpuModel(r.model) : null; };
const truthOf = row => (row.set.startsWith('holdout5:') && row.set !== 'holdout5:main') || (row.set.startsWith('holdout6:') && !row.set.startsWith('holdout6:main')) ? null : row.truth;
const gate = r => {
  const rd = r.result.readings.filter(x => x.stage === 'resized-upload');
  const sideways = rd.some(x => { const xs = x.box.map(p => p[0]), ys = x.box.map(p => p[1]); return Math.max(...ys) - Math.min(...ys) > 1.3 * (Math.max(...xs) - Math.min(...xs)); });
  const weak = rd.length > 0 && rd.reduce((a, x) => a + x.confidence, 0) / rd.length < .5;
  return rd.length <= cap && /(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b/i.test(r.analysis) && (sideways || weak);
};
const d = load('default'), v = load(mode);
let gained = 0, lost = 0, wrong = 0, trig = 0; const h = {}, secs = [];
for (const [k, r] of Object.entries(d)) {
  const t = truthOf(r), a0 = answer(r);
  const use = !r.result.accepted && gate(r);
  if (use) trig++;
  const row = use ? v[k] : r, a = answer(row);
  secs.push(use ? v[k].seconds : r.seconds);
  if (a !== a0) { if (a && a === t) gained++; else if (a) wrong++; else if (a0 === t) lost++; }
  const key = r.set === 'holdout5:main' ? 'holdout5:' + r.bucket : r.set;
  if (/main-core|^holdout4$/.test(key)) { const s = h[key] ||= [0, 0]; if (a) s[a === t ? 0 : 1]++; }
}
secs.sort((x, y) => x - y);
console.log(mode, 'gated: triggered', trig, 'gained', gained, 'lost', lost, 'newWrong', wrong, JSON.stringify(h), 'sec p50', secs[Math.floor(secs.length / 2)], 'p95', secs[Math.floor(secs.length * .95)], 'total', Math.round(secs.reduce((x, y) => x + y)));
