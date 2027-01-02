const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const projectRoot = path.resolve(__dirname, '..');

test('推薦的 CPU 與 GPU 會在資料載入後自動帶入瓦數計算器', () => {
  const recommendScript = fs.readFileSync(path.join(projectRoot, 'public', 'recommend.js'), 'utf8');
  const toolsPage = fs.readFileSync(path.join(projectRoot, 'public', 'tools.html'), 'utf8');

  assert.match(recommendScript, /if \(productType === 'desktop'\) \{[\s\S]*?toolsLink\.href = getCalculatorUrl\(item\)/);
  assert.match(recommendScript, /value && value !== 'UNKNOWN'/);
  assert.match(toolsPage, /Promise\.allSettled\(\[gpuDataRequest, cpuDataRequest\]\)/);
  assert.match(toolsPage, /\.then\(autoSelectModelFromURL\)/);
  assert.match(toolsPage, /const matchedCpuRow = findCpuRow\(queryCpu\)/);
});

test('推薦表單可選桌機或筆電、全新或二手，並連同用途送出', () => {
  const recommendPage = fs.readFileSync(path.join(projectRoot, 'public', 'recommend.html'), 'utf8');
  const recommendScript = fs.readFileSync(path.join(projectRoot, 'public', 'recommend.js'), 'utf8');

  assert.match(recommendPage, /id="usage-field"/);
  for (const value of ['desktop', 'laptop', 'new', 'used', 'gaming', 'office']) {
    assert.ok(recommendPage.includes(`<option value="${value}">`), value);
  }
  assert.match(recommendScript, /JSON\.stringify\(\{ budget, usage, productType, condition \}\)/);
});
