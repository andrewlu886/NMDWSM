const {
  DEFAULT_HALF_LIFE_DAYS,
  computeTimeDecayWeight,
  fitExponentialDecay,
  blendWithUncertainty,
  coldStartEstimate,
  selectColdStartProxy
} = require('./valuation');
const { selectAdjustment } = require('./formula-parameter-agent');
const { reviewValuation } = require('./valuation-ai-reviewer');

const monthCount = samples => new Set(samples.map(row => Math.round(Number(row.elapsedMonths) * 10) / 10)).size;

function weightedMean(values, weights) {
  const wSum = weights.reduce((sum, w) => sum + w, 0);
  if (!(wSum > 0)) return 0;
  return values.reduce((sum, v, i) => sum + v * weights[i], 0) / wSum;
}

function weightedStdDev(values, weights, avg) {
  const wSum = weights.reduce((sum, w) => sum + w, 0);
  if (!(wSum > 0)) return 0;
  const variance = values.reduce((sum, v, i) => sum + weights[i] * ((v - avg) ** 2), 0) / wSum;
  return Math.sqrt(Math.max(0, variance));
}

function validMarketDeals(rows) {
  return Array.isArray(rows) && rows.every(row => row && Number.isFinite(row.price) && row.price > 0 &&
    Number.isFinite(row.elapsedMonths) && row.elapsedMonths >= 0);
}

function attachEffectiveWeights(samples, referenceDate = new Date(), halfLifeDays = DEFAULT_HALF_LIFE_DAYS) {
  return samples.map(row => {
    const baseWeight = Number.isFinite(Number(row.weight)) && Number(row.weight) > 0 ? Number(row.weight) : 1;
    const timeWeight = row.soldAt ? computeTimeDecayWeight(row.soldAt, referenceDate, halfLifeDays) : 1;
    return {
      ...row,
      weight: baseWeight * timeWeight
    };
  });
}

function isReasonableMarketCurve(k, d, launchPrice, predictedPrice, options = {}) {
  if (!Number.isFinite(k) || !Number.isFinite(d) || !Number.isFinite(predictedPrice)) return false;
  if (d < 0 || d > 0.08) return false;
  const maxK = Number.isFinite(options.maxK) ? options.maxK : 1.5;
  if (k < -0.15 || k > maxK) return false;
  if (predictedPrice < launchPrice * 0.08 || predictedPrice > launchPrice * 1.05) return false;
  return true;
}

/**
 * 若同晶片家族下有多款不同廠牌具體型號（各自有市場樣本），
 * 按各型號原價比率正規化為目標原價尺度，彙總成同晶片虛擬代理曲線。
 */
function buildChipFamilyAggregateCandidate(target, catalog, referenceDate) {
  if (!target.chipFamily || !(target.launchPrice > 0)) return null;
  const peers = catalog.filter(item =>
    item.model !== target.model &&
    item.chipFamily === target.chipFamily &&
    item.launchPrice > 0 &&
    Array.isArray(item.samples) &&
    item.samples.length > 0
  );
  if (peers.length < 2) return null;

  const combined = [];
  for (const peer of peers) {
    const ratio = target.launchPrice / peer.launchPrice;
    const weighted = attachEffectiveWeights(peer.samples, referenceDate);
    for (const s of weighted) {
      combined.push({
        elapsedMonths: s.elapsedMonths,
        price: s.price * ratio,
        weight: s.weight
      });
    }
  }
  if (monthCount(combined) < 2 || combined.length < 3) return null;
  try {
    const { k, d } = fitExponentialDecay(target.launchPrice, combined);
    const pred = target.launchPrice * Math.exp(-k - d * target.elapsedMonths);
    const maxK = target.category === 'gpu' ? 0.45 : 0.85;
    if (!isReasonableMarketCurve(k, d, target.launchPrice, pred, { maxK })) return null;
  } catch {
    return null;
  }
  return {
    model: `${target.chipFamily}（同晶片彙總）`,
    category: target.category,
    chipVendor: target.chipVendor,
    chipFamily: target.chipFamily,
    gen: target.gen,
    vramGb: target.vramGb,
    launchPrice: target.launchPrice,
    samples: combined,
    isChipFamilyAggregate: true,
    source: 'chip_family_aggregate'
  };
}

async function estimateFromMarket(target, samples, catalog, source, options = {}) {
  const referenceDate = options.referenceDate || new Date();
  const weightedSamples = attachEffectiveWeights(samples || [], referenceDate);
  const n = weightedSamples.length;
  const isStrictReference = source === 'amd_workbook' || source === 'request';
  const effectiveSampleCount = weightedSamples.reduce((sum, row) => sum + row.weight, 0);

  let result;
  let formulaPrice;
  let marketPrice = null;
  let mape = null;
  let decayRate = null;
  let proxyModel = null;
  let adjustment = null;
  let basis;
  let method;
  let usedDirectFit = false;

  if (monthCount(weightedSamples) >= 2 && target.launchPrice > 0) {
    const { k, d } = fitExponentialDecay(target.launchPrice, weightedSamples);
    const predict = month => target.launchPrice * Math.exp(-k - d * month);
    const candidateFormulaPrice = predict(target.elapsedMonths);

    if (isStrictReference || isReasonableMarketCurve(k, d, target.launchPrice, candidateFormulaPrice)) {
      usedDirectFit = true;
      method = 'exponential_blend';
      decayRate = d;
      formulaPrice = candidateFormulaPrice;
      const weights = weightedSamples.map(row => row.weight);
      mape = weightedMean(
        weightedSamples.map(row => Math.abs(predict(row.elapsedMonths) - row.price) / row.price),
        weights
      );
      const atMonth = weightedSamples.filter(row => row.elapsedMonths === target.elapsedMonths);
      // At an unseen month, carry each observed price to the requested age before blending.
      const priceRows = atMonth.length
        ? atMonth.map(row => ({ price: row.price, weight: row.weight }))
        : weightedSamples.map(row => ({
          price: row.price * Math.exp(-d * (target.elapsedMonths - row.elapsedMonths)),
          weight: row.weight
        }));
      const prices = priceRows.map(r => r.price);
      const priceWeights = priceRows.map(r => r.weight);
      marketPrice = weightedMean(prices, priceWeights);
      const marketStdDev = weightedStdDev(prices, priceWeights, marketPrice);
      const credCount = isStrictReference ? n : effectiveSampleCount;
      result = blendWithUncertainty({ formulaPrice, marketPrice, marketStdDev, sampleCount: credCount });
      const sourceLabel = source === 'amd_workbook'
        ? '年度行情節點'
        : source === 'used_sales_listed'
          ? '二手已售出樣本（含 180 天半衰期時間加權）'
          : '市場樣本';
      basis = `依 ${n} 筆${sourceLabel}擬合，公式價 NT$${Math.round(formulaPrice)}，${atMonth.length ? '同月行情' : '換算至指定月數的行情'} NT$${Math.round(marketPrice)}，市場權重 ${+(result.z * 100).toFixed(2)}%。`;
    }
  }

  if (!usedDirectFit) {
    const proxyMaxK = target.category === 'gpu' ? 0.45 : 0.85;
    const weightedCatalog = (catalog || [])
      .filter(item => item && item.launchPrice > 0 && Array.isArray(item.samples) && monthCount(item.samples) >= 2)
      .map(item => ({
        ...item,
        samples: attachEffectiveWeights(item.samples, referenceDate)
      }))
      .filter(item => {
        if (item.source === 'amd_workbook') return true;
        // 論壇實價資料作為跨型號冷啟動代理時，須至少 3 筆樣本且折舊曲線合理，避免少數極端報價污染整代型號。
        if (item.samples.length < 3) return false;
        try {
          const { k, d } = fitExponentialDecay(item.launchPrice, item.samples);
          const pred = item.launchPrice * Math.exp(-k - d * target.elapsedMonths);
          return isReasonableMarketCurve(k, d, item.launchPrice, pred, { maxK: proxyMaxK });
        } catch {
          return false;
        }
      });

    const chipAggregate = buildChipFamilyAggregateCandidate(target, catalog || [], referenceDate);
    const candidates = chipAggregate ? [chipAggregate, ...weightedCatalog] : weightedCatalog;
    const proxy = target.launchPrice > 0 ? selectColdStartProxy(target, candidates) : undefined;

    if (proxy) {
      method = 'proxy_exponential';
      proxyModel = proxy.model;
      adjustment = await selectAdjustment(target, {
        model: proxy.model,
        chipFamily: proxy.chipFamily,
        gen: proxy.gen,
        vramGb: proxy.vramGb,
        launchPrice: proxy.launchPrice
      });
      const estimate = coldStartEstimate({ target, catalog: [proxy], agent1Level: adjustment.level });
      decayRate = estimate.d;
      formulaPrice = target.launchPrice * Math.exp(-estimate.k - estimate.d * target.elapsedMonths);
      if (n > 0) {
        const carried = weightedSamples.map(row => ({
          price: row.price * Math.exp(-estimate.d * (target.elapsedMonths - row.elapsedMonths)),
          weight: row.weight
        }));
        const prices = carried.map(r => r.price);
        const weights = carried.map(r => r.weight);
        marketPrice = weightedMean(prices, weights);
        const marketStdDev = weightedStdDev(prices, weights, marketPrice);
        result = blendWithUncertainty({
          formulaPrice,
          marketPrice,
          marketStdDev,
          sampleCount: isStrictReference ? n : effectiveSampleCount
        });
        basis = `同型號可用月數不足，以 ${proxy.model} 的折舊曲線（調整檔位 ${adjustment.level}）結合自身 ${n} 筆已售樣本推估，市場權重 ${+(result.z * 100).toFixed(2)}%。`;
      } else {
        result = estimate.estimateAtMonth(target.elapsedMonths);
        basis = `同型號可用月數不足，以 ${proxy.model} 的折舊曲線推估，調整檔位 ${adjustment.level}，區間 ±20%。`;
      }
    } else if (n > 0) {
      method = 'single_month_reference';
      const prices = weightedSamples.map(row => row.price);
      const weights = weightedSamples.map(row => row.weight);
      formulaPrice = weightedMean(prices, weights);
      result = blendWithUncertainty({ formulaPrice });
      basis = `僅有 ${n} 筆鄰近月數（約第 ${Math.round(weightedSamples[0].elapsedMonths)} 個月）行情且缺少可擬合代理曲線，暫以時間加權均價估算，區間 ±20%。`;
    } else {
      return null;
    }
  }

  if (![result.price, result.range.min, result.range.max].every(Number.isSafeInteger)) {
    throw new RangeError('輸入樣本無法產生有效的新台幣估價。');
  }
  const blending = {
    z: result.z,
    formulaWeight: result.formulaWeight,
    radius: result.radius,
    sampleCount: n,
    effectiveSampleCount: Number(effectiveSampleCount.toFixed(3)),
    formulaPrice,
    marketPrice,
    source
  };
  const aiReview = await reviewValuation({
    model: target.model,
    elapsedMonths: target.elapsedMonths,
    price: result.price,
    range: result.range,
    blending,
    proxyModel,
    decayRate,
    mape
  }, basis);

  return {
    success: true,
    pricingMode: 'test',
    pricingFormula: method,
    price: result.price,
    range: result.range,
    blending,
    confidence: Math.round(100 * result.z),
    confidenceBasis: 'marketWeightPercent',
    calculation: {
      originalPrice: target.launchPrice,
      elapsedMonths: target.elapsedMonths,
      monthlyDecayRate: decayRate
    },
    proxyModel,
    adjustment,
    aiReview
  };
}

module.exports = { estimateFromMarket, validMarketDeals };
