const test = require('node:test');
const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const { once } = require('node:events');
const { createServer } = require('node:http');
const { createInterface } = require('node:readline');
const path = require('node:path');
const fs = require('node:fs');
const os = require('node:os');
const sqlite3 = require('sqlite3');
const { estimateElapsedMonths } = require('../src/services/elapsed-months-estimator');

test('三階 elapsed_months 換算器涵蓋購買日、保固到期（含延保與 URL 排除）與上市日推定', () => {
  // 第一階：購買日期原文
  const r1 = estimateElapsedMonths({
    category: 'cpu',
    model: 'Ryzen 5 7500F',
    postDate: '2026-10-15T00:00:00Z',
    purchaseDateRaw: '2025/04/15 原價屋購入'
  });
  assert.equal(r1.elapsedSource, 'purchase_date');
  assert.equal(r1.weight, 1.0);
  assert.ok(r1.elapsedMonths >= 17.5 && r1.elapsedMonths <= 18.5);

  // 第二階：保固到期日反推（忽略圖片 URL 內的年月，並正確識別 4~5 年延保）
  const r2 = estimateElapsedMonths({
    category: 'gpu',
    model: 'GIGABYTE RTX5070Ti EAGLE OC SFF 16G',
    postDate: '2025-06-11T00:00:00Z',
    warrantyRaw: 'https://r2.uploads.tw/2026/11/photo.webp\n保固到2030.3.15'
  });
  assert.equal(r2.elapsedSource, 'warranty_expiry');
  assert.equal(r2.weight, 0.85);
  assert.ok(r2.elapsedMonths >= 2 && r2.elapsedMonths <= 4);

  // 第三階：無購買日與保固日，退回上市日推定
  const r3 = estimateElapsedMonths({
    category: 'gpu',
    model: 'MSI RTX3080Ti VENTUS 3X 12G OC',
    postDate: '2026-03-28T00:00:00Z',
    warrantyRaw: '以上均過保'
  });
  assert.equal(r3.elapsedSource, 'release_date');
  assert.equal(r3.weight, 0.5);
  assert.ok(r3.elapsedMonths >= 36);
});

test('POST /api/valuation 支援市場實價、730天時間窗＋衰減權重、跨板卡廠冷啟動與 AI 離線隔離', async t => {
  let online = false;
  const calls = [];
  const ollama = createServer(async (req, res) => {
    let body = '';
    for await (const chunk of req) body += chunk;
    const { messages } = JSON.parse(body);
    calls.push(messages);
    if (!online) { res.writeHead(503); return res.end(); }
    const content = messages[0].content.includes('level')
      ? { level: 1 }
      : { verdict: 'approved', userSummary: '已核對區間與公式。' };
    res.end(JSON.stringify({ message: { content: JSON.stringify(content) } }));
  });
  ollama.listen(0, '127.0.0.1');
  await once(ollama, 'listening');
  t.after(() => ollama.close());

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'valuation-market-'));
  const dbPath = path.join(dir, 'test.db');
  const child = spawn(process.execPath, ['public/server.js'], {
    cwd: path.resolve(__dirname, '..'),
    stdio: ['ignore', 'pipe', 'inherit'],
    env: {
      ...process.env,
      PORT: '0',
      DB_PATH: dbPath,
      VALUATION_API_URL: '',
      OLLAMA_BASE_URL: 'http://127.0.0.1:' + ollama.address().port
    }
  });
  t.after(async () => {
    if (child.exitCode === null && !child.signalCode) {
      const stopped = once(child, 'exit');
      child.kill();
      await stopped;
    }
    fs.rmSync(dir, { recursive: true, force: true });
  });

  let base;
  for await (const line of createInterface({ input: child.stdout })) {
    base = line.match(/測試首頁: (http:\/\/localhost:\d+)/)?.[1];
    if (base) break;
  }
  assert.ok(base);

  async function post(extra = {}) {
    const response = await fetch(base + '/api/valuation', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      signal: AbortSignal.timeout(10000),
      body: JSON.stringify({
        category: 'gpu',
        model: 'RX 7800 XT',
        brand: 'AMD',
        originalPrice: 17990,
        totalWarrantyMonths: 36,
        elapsedMonths: 24,
        ...extra
      })
    });
    return [response.status, await response.json()];
  }

  // 驗證統一型號表（1,262 款可選具體型號、66 款概括型號與 4 款重複主機板軟隱藏、RM5NRW 名稱已校正）
  const [cpuOpts, gpuOpts, mbOpts, ramOpts] = await Promise.all(
    ['cpu', 'gpu', 'motherboard', 'ram'].map(cat =>
      fetch(`${base}/api/valuation/model-options?category=${cat}`).then(r => r.json())
    )
  );
  assert.equal(cpuOpts.data.length, 119);
  assert.equal(gpuOpts.data.length, 458);
  assert.equal(mbOpts.data.length, 394);
  assert.equal(ramOpts.data.length, 291);
  assert.ok(!gpuOpts.data.some(item => item.canonicalModel === 'RTX 4090' || item.canonicalModel === 'RX 7800 XT'));
  assert.ok(!mbOpts.data.some(item => item.canonicalModel === 'AMD AM5 B650'));
  assert.ok(!mbOpts.data.some(item =>
    ['ASUS PRIME H610I-PLUS-CSM', 'ASUS PRIME H610M-E-CSM', 'ASUS PRIME H610M-K-CSM', 'MSI PRO H610M-S'].includes(item.canonicalModel)
  ));
  assert.ok(ramOpts.data.some(item =>
    item.canonicalModel.includes('Ripjaws M5 Neo RGB White') && item.canonicalModel.includes('RM5NRW')
  ));

  // 驗證基準節點與 request 傳入樣本完全相容
  const nodes = [14000, 11800, 9500].map((price, i) => ({ price, elapsedMonths: (i + 1) * 12 }));
  for (const [input, source] of [[{ marketDeals: nodes }, 'request'], [{}, 'amd_workbook']]) {
    const [status, value] = await post(input);
    assert.equal(status, 200);
    assert.equal(value.price, 11688);
    assert.deepEqual(value.range, { min: 9789, max: 13587 });
    assert.equal(value.blending.radius, 0.1625);
    assert.equal(value.blending.z, 0.375);
    assert.equal(value.blending.source, source);
    assert.equal(value.hardware.canonicalModel, 'RX 7800 XT');
    assert.equal(value.warranty.remainingMonths, 12);
    assert.equal(value.aiReview.status, 'fallback');
    assert.match(value.aiReview.userSummary, /37.5%/);
  }

  // 驗證 730 天時間窗（800 天前與 valid=0 被排除，200 天前仍納入且受半衰期衰減）＋ 跨板卡廠同晶片冷啟動
  const db = new sqlite3.Database(dbPath);
  try {
    await new Promise((resolve, reject) => db.exec(`
      WITH observations(month, price, age, valid) AS (VALUES
        (12, 15000, '-5 days', 1),
        (24, 12000, '-1 day', 1),
        (24, 500, '-800 days', 1),
        (24, 600, '-1 day', 0))
      INSERT INTO valuation_market_deals(hardware_model_id, elapsed_months, price, sold_at, valid)
      SELECT id, month, price, datetime('now', age), valid FROM hardware_models, observations
      WHERE canonical_model = 'RX 7800 XT' AND category = 'gpu';

      INSERT INTO valuation_market_deals(hardware_model_id, elapsed_months, price, launch_price, sold_at, source, valid)
      SELECT id, 6, 26000, 30990, datetime('now', '-30 days'), 'used_sales_listed', 1
      FROM hardware_models WHERE category = 'gpu' AND canonical_model = 'MSI RTX5070 12G GAMING TRIO OC';

      INSERT INTO valuation_market_deals(hardware_model_id, elapsed_months, price, launch_price, sold_at, source, valid)
      SELECT id, 12, 23500, 30990, datetime('now', '-20 days'), 'used_sales_listed', 1
      FROM hardware_models WHERE category = 'gpu' AND canonical_model = 'MSI RTX5070 12G GAMING TRIO OC';

      INSERT INTO valuation_market_deals(hardware_model_id, elapsed_months, price, launch_price, sold_at, source, valid)
      SELECT id, 18, 21000, 30990, datetime('now', '-10 days'), 'used_sales_listed', 1
      FROM hardware_models WHERE category = 'gpu' AND canonical_model = 'MSI RTX5070 12G GAMING TRIO OC';`,
    error => (error ? reject(error) : resolve())));

    const [, saved] = await post();
    assert.equal(saved.price, 12000);
    assert.equal(saved.blending.sampleCount, 2);
    assert.equal(saved.blending.source, 'sale');
    assert.equal((await post({ marketDeals: nodes }))[1].price, 11688);

    // ASUS RTX 5070 沒有自身成交紀錄，應跨板卡廠借用同晶片 MSI RTX 5070 曲線！
    const [asusStatus, asusCold] = await post({
      model: 'ASUS PRIME-RTX5070-12G',
      brand: 'ASUS',
      originalPrice: 30990,
      elapsedMonths: 12
    });
    assert.equal(asusStatus, 200);
    assert.equal(asusCold.pricingFormula, 'proxy_exponential');
    assert.equal(asusCold.proxyModel, 'MSI RTX5070 12G GAMING TRIO OC');
  } finally {
    await new Promise((resolve, reject) => db.close(error => (error ? reject(error) : resolve())));
  }

  online = true;
  const [, cold] = await post({ model: 'RX 7600', originalPrice: 8990, marketDeals: [] });
  assert.equal(cold.proxyModel, 'RX 7600 XT');
  assert.equal(cold.price, 5262);
  assert.equal(cold.blending.radius, 0.20);
  assert.equal(cold.aiReview.status, 'completed');
  assert.ok(!calls.at(-1)[1].content.includes('agent1Level'));
  assert.equal((await post({ marketDeals: [{ price: -1, elapsedMonths: 1 }] }))[0], 400);
});
