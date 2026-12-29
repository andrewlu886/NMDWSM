/**
 * Golden Test Cases：二手硬體 AI 動態估價、冷啟動與雙 Agent 驗算基準測試
 * -------------------------------------------------------------------------
 * 執行方式：
 *   node --test test/valuation-golden-cases.test.js
 */

const test = require('node:test');
const assert = require('node:assert/strict');

const {
  fitExponentialDecay,
  blendWithUncertainty,
  coldStartEstimate,
  calibrateWithDeadband,
  selectColdStartProxy,
  computeTimeDecayWeight
} = require('../src/services/valuation');

const AMD_GOLDEN_CATALOG = [
  {
    model: 'RX 7900 XTX', gen: 7000, vramGb: 24, launchPrice: 32990,
    samples: [{ elapsedMonths: 12, price: 24500 }, { elapsedMonths: 24, price: 20500 }, { elapsedMonths: 36, price: 16500 }]
  },
  {
    model: 'RX 7900 XT', gen: 7000, vramGb: 20, launchPrice: 26990,
    samples: [{ elapsedMonths: 12, price: 18500 }, { elapsedMonths: 24, price: 15000 }, { elapsedMonths: 36, price: 12000 }]
  },
  {
    model: 'RX 7800 XT', gen: 7000, vramGb: 16, launchPrice: 17990,
    samples: [{ elapsedMonths: 12, price: 14000 }, { elapsedMonths: 24, price: 11800 }, { elapsedMonths: 36, price: 9500 }]
  },
  {
    model: 'RX 7700 XT', gen: 7000, vramGb: 12, launchPrice: 15490,
    samples: [{ elapsedMonths: 12, price: 11000 }, { elapsedMonths: 24, price: 9200 }, { elapsedMonths: 36, price: 7500 }]
  },
  {
    model: 'RX 7600 XT', gen: 7000, vramGb: 16, launchPrice: 11490,
    samples: [{ elapsedMonths: 12, price: 8800 }, { elapsedMonths: 24, price: 7200 }, { elapsedMonths: 36, price: 5800 }]
  },
  {
    model: 'RX 7600', gen: 7000, vramGb: 8, launchPrice: 8990,
    samples: [{ elapsedMonths: 12, price: 6800 }, { elapsedMonths: 24, price: 5400 }, { elapsedMonths: 36, price: 4200 }]
  },
  {
    model: 'RX 6800 XT', gen: 6000, vramGb: 16, launchPrice: 22990,
    samples: [{ elapsedMonths: 12, price: 13500 }, { elapsedMonths: 24, price: 10500 }, { elapsedMonths: 36, price: 8200 }]
  },
  {
    model: 'RX 6600', gen: 6000, vramGb: 8, launchPrice: 9990,
    samples: [{ elapsedMonths: 12, price: 5600 }, { elapsedMonths: 24, price: 4200 }, { elapsedMonths: 36, price: 3200 }]
  }
];

test('案例 ①：有同型號行情（RX 7800 XT / 7700 XT / 6800 XT）採連續指數折舊＋信度加權，非直線插值', () => {
  const expectedGolden = [
    { model: 'RX 7800 XT', p12Blend: 14067, p18: 12804, p24Blend: 11688, p30: 10547, p36Blend: 9546, maxMape: 1.5 },
    { model: 'RX 7700 XT', p12Blend: 11029, p18: 10038, p24Blend: 9151,  p30: 8289,  p36Blend: 7520, maxMape: 1.0 },
    { model: 'RX 6800 XT', p12Blend: 13494, p18: 11910, p24Blend: 10509, p30: 9282,  p36Blend: 8197, maxMape: 0.5 }
  ];

  for (const exp of expectedGolden) {
    const gpu = AMD_GOLDEN_CATALOG.find(item => item.model === exp.model);
    const { k, d } = fitExponentialDecay(gpu.launchPrice, gpu.samples);
    const n = gpu.samples.length;

    const pred18 = blendWithUncertainty({
      formulaPrice: gpu.launchPrice * Math.exp(-k - d * 18),
      marketPrice: null,
      sampleCount: 0
    });
    const pred30 = blendWithUncertainty({
      formulaPrice: gpu.launchPrice * Math.exp(-k - d * 30),
      marketPrice: null,
      sampleCount: 0
    });
    assert.equal(pred18.price, exp.p18, `${exp.model} 18 個月推估價應為 ${exp.p18}`);
    assert.equal(pred30.price, exp.p30, `${exp.model} 30 個月推估價應為 ${exp.p30}`);

    const [s12, s24, s36] = gpu.samples;
    const b12 = blendWithUncertainty({ formulaPrice: gpu.launchPrice * Math.exp(-k - d * 12), marketPrice: s12.price, sampleCount: n });
    const b24 = blendWithUncertainty({ formulaPrice: gpu.launchPrice * Math.exp(-k - d * 24), marketPrice: s24.price, sampleCount: n });
    const b36 = blendWithUncertainty({ formulaPrice: gpu.launchPrice * Math.exp(-k - d * 36), marketPrice: s36.price, sampleCount: n });

    assert.equal(b12.price, exp.p12Blend);
    assert.equal(b24.price, exp.p24Blend);
    assert.equal(b36.price, exp.p36Blend);
    assert.equal(b12.z, 0.375);
    assert.equal(b12.radius, 0.1625);

    const mape = gpu.samples.reduce((sum, s) => {
      const f = gpu.launchPrice * Math.exp(-k - d * s.elapsedMonths);
      return sum + Math.abs(f - s.price) / s.price;
    }, 0) / n * 100;
    assert.ok(mape < exp.maxMape, `${exp.model} 擬合 MAPE (${mape.toFixed(2)}%) 應小於 ${exp.maxMape}%`);
  }
});

test('案例 ②：零成交冷啟動（隱藏 RX 7600 全部行情）採同世代錨點 RX 7600 XT ＋ Agent 1 檔位 +1', () => {
  const rx7600 = AMD_GOLDEN_CATALOG.find(item => item.model === 'RX 7600');
  const catalogWithout7600 = AMD_GOLDEN_CATALOG.filter(item => item.model !== 'RX 7600');

  const coldStart = coldStartEstimate({
    target: { model: rx7600.model, gen: rx7600.gen, vramGb: rx7600.vramGb, launchPrice: rx7600.launchPrice },
    catalog: catalogWithout7600,
    agent1Level: +1
  });

  assert.equal(coldStart.proxyModel, 'RX 7600 XT');
  assert.equal(coldStart.proxyGen, 7000);

  const expectedPrices = { 12: 6639, 24: 5262, 36: 4171 };
  let totalAbsPctErr = 0;

  for (const sample of rx7600.samples) {
    const res = coldStart.estimateAtMonth(sample.elapsedMonths);
    assert.equal(res.price, expectedPrices[sample.elapsedMonths], `RX 7600 ${sample.elapsedMonths} 個月冷啟動估價不符`);
    assert.equal(res.z, 0);
    assert.equal(res.radius, 0.2);
    assert.ok(sample.price >= res.range.min && sample.price <= res.range.max);
    totalAbsPctErr += Math.abs(res.price - sample.price) / sample.price * 100;
  }

  const mape = totalAbsPctErr / rx7600.samples.length;
  assert.ok(mape < 2.5);
});

test('案例 ③：具體板卡三層分層代理（同晶片跨板卡廠優先、嚴禁 NVIDIA/AMD 跨陣營）', () => {
  const target = {
    category: 'gpu',
    model: 'ASUS TUF-RTX4070-O12G-GAMING',
    manufacturer: 'ASUS',
    launchPrice: 21990
  };
  const catalog = [
    { category: 'gpu', model: 'RX 7800 XT', manufacturer: 'AMD', launchPrice: 17990, samples: [] },
    { category: 'gpu', model: 'ASUS DUAL-RTX4060-O8G', manufacturer: 'ASUS', launchPrice: 11990, samples: [] },
    { category: 'gpu', model: 'MSI RTX4070 12G VENTUS 3X OC', manufacturer: 'MSI', launchPrice: 20990, samples: [] }
  ];
  const proxy = selectColdStartProxy(target, catalog);
  assert.equal(proxy.model, 'MSI RTX4070 12G VENTUS 3X OC', '應優先借用同晶片 RTX 4070（即使板卡廠不同）');

  // 若目錄中僅剩 AMD 顯卡，NVIDIA 目標卡絕不可跨陣營借用 AMD 顯卡
  const crossVendor = selectColdStartProxy(target, [catalog[0]]);
  assert.equal(crossVendor, undefined);
});

test('案例 ④：180 天半衰期時間衰減權重計算正確', () => {
  const ref = new Date('2026-12-29T00:00:00Z');
  assert.equal(computeTimeDecayWeight('2026-12-29T00:00:00Z', ref, 180), 1);
  const halfYearAgo = new Date(ref.getTime() - 180 * 86400 * 1000).toISOString();
  assert.ok(Math.abs(computeTimeDecayWeight(halfYearAgo, ref, 180) - 0.5) < 1e-6);
  const oneYearAgo = new Date(ref.getTime() - 360 * 86400 * 1000).toISOString();
  assert.ok(Math.abs(computeTimeDecayWeight(oneYearAgo, ref, 180) - 0.25) < 1e-6);
});

test('動態浮動區間邊界：永遠受限於 ±10% 至 ±20% 之間', () => {
  const highData = blendWithUncertainty({ formulaPrice: 10000, marketPrice: 10000, sampleCount: 1000, marketStdDev: 0 });
  assert.ok(highData.radius >= 0.10 && highData.radius <= 0.102);

  const noData = blendWithUncertainty({ formulaPrice: 10000, marketPrice: null, sampleCount: 0, marketStdDev: 0 });
  assert.equal(noData.radius, 0.20);

  const noisyData = blendWithUncertainty({ formulaPrice: 10000, marketPrice: 10000, sampleCount: 20, marketStdDev: 5000 });
  assert.equal(noisyData.radius, 0.20);
});

test('Agent 2 驗算指標：同世代階梯單調性與時間邊界壓力測試', () => {
  const rx7000Order = ['RX 7900 XTX', 'RX 7900 XT', 'RX 7800 XT', 'RX 7700 XT', 'RX 7600 XT', 'RX 7600'];
  const fittedMap = new Map();

  for (const model of rx7000Order) {
    const gpu = AMD_GOLDEN_CATALOG.find(item => item.model === model);
    const { k, d } = fitExponentialDecay(gpu.launchPrice, gpu.samples);
    fittedMap.set(model, { gpu, k, d });

    const ratio1m = Math.exp(-k - d * 1);
    const ratio36m = Math.exp(-k - d * 36);
    assert.ok(ratio1m < 0.95);
    assert.ok(ratio36m >= 0.30 && ratio36m <= 0.65);
  }

  for (const month of [12, 24, 36]) {
    for (let i = 0; i < rx7000Order.length - 1; i += 1) {
      const upper = fittedMap.get(rx7000Order[i]);
      const lower = fittedMap.get(rx7000Order[i + 1]);
      const upperPrice = upper.gpu.launchPrice * Math.exp(-upper.k - upper.d * month);
      const lowerPrice = lower.gpu.launchPrice * Math.exp(-lower.k - lower.d * month);
      assert.ok(upperPrice > lowerPrice);
    }
  }
});

test('背景排程自動修正：10% 雜訊容忍帶（Deadband）防震盪驗證', () => {
  const withinDeadband = calibrateWithDeadband({
    currentDecayRate: 0.018,
    formulaPrice: 10800,
    marketPrice: 10000,
    sampleCount: 10
  });
  assert.equal(withinDeadband.updated, false);
  assert.equal(withinDeadband.decayRate, 0.018);

  const overEstimate = calibrateWithDeadband({
    currentDecayRate: 0.018,
    formulaPrice: 12000,
    marketPrice: 10000,
    sampleCount: 10
  });
  assert.equal(overEstimate.updated, true);
  assert.equal(overEstimate.decayRate, 0.026);

  const extremeUnderEstimate = calibrateWithDeadband({
    currentDecayRate: 0.018,
    formulaPrice: 6500,
    marketPrice: 10000,
    sampleCount: 10
  });
  assert.equal(extremeUnderEstimate.updated, true);
  assert.equal(extremeUnderEstimate.decayRate, 0.006);
});
