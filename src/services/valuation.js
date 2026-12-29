const TEST_WARNING = '目前使用測試公式，結果僅供功能測試，不代表實際市場價格。';
const UNSUPPORTED_MODEL_MESSAGE = '目前尚未支援此型號';
const { valuationFormulaRules } = require('../data/valuation-formulas');
const { extractHardwareTaxonomy } = require('./hardware-taxonomy');

const conditionFactors = {
  like_new: 0.92,
  good: 0.82,
  fair: 0.68,
  poor: 0.45
};

const peripheralBrandTiers = {
  S: {
    k: 0.03,
    startAppearance: { good: 0.60, minor: 0.45, heavy: 0.25 },
    startUsage: { good: 0.35, minor: 0.30, heavy: 0.15 },
    floorAppearance: { good: 0.25, minor: 0.15, heavy: 0.05 },
    floorUsage: { good: 0.15, minor: 0.10, heavy: 0.05 }
  },
  A: {
    k: 0.06,
    startAppearance: { good: 0.50, minor: 0.35, heavy: 0.07 },
    startUsage: { good: 0.40, minor: 0.25, heavy: 0.08 },
    floorAppearance: { good: 0.25, minor: 0.10, heavy: 0.02 },
    floorUsage: { good: 0.15, minor: 0.10, heavy: 0.03 }
  },
  B: {
    k: 0.10,
    startAppearance: { good: 0.40, minor: 0.25, heavy: 0.10 },
    startUsage: { good: 0.25, minor: 0.15, heavy: 0.05 },
    floorAppearance: { good: 0.10, minor: 0.05, heavy: 0 },
    floorUsage: { good: 0.05, minor: 0.05, heavy: 0 }
  }
};

function getPeripheralBrandTier(brandInput) {
  const brand = String(brandInput || '').toLowerCase().trim();
  if (/wooting|finalmouse|vaxee|zowie|hhkb|leopold|matrix|keycult|rog|asus/i.test(brand)) return 'S';
  if (/logitech|logi|razer|keychron|ducky|steelseries|corsair|hyperx|akko/i.test(brand)) return 'A';
  if (/lexma|bfriend|fantech|rapoo|dareu|e-yooso/i.test(brand)) return 'B';
  return 'A';
}

function calculatePeripheralValuation(input) {
  const formulaConfig = getFormulaConfig(input);
  const originalPrice = Number(input.originalPrice);
  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  const usage = ['good', 'minor', 'heavy'].includes(input.details?.usageCondition)
    ? input.details.usageCondition
    : 'good';
  const appearance = ['good', 'minor', 'heavy'].includes(input.details?.appearanceCondition)
    ? input.details.appearanceCondition
    : 'good';
  if (!Number.isFinite(originalPrice) || originalPrice <= 0) {
    throw new TypeError('新品參考價必須大於 0。');
  }

  const tierKey = getPeripheralBrandTier(input.brand);
  const tier = formulaConfig.peripheralBrandTiers[tierKey];
  const startRatio = tier.startAppearance[appearance] + tier.startUsage[usage];
  const floorRatio = tier.floorAppearance[appearance] + tier.floorUsage[usage];
  const startPrice = originalPrice * startRatio;
  const floorPrice = originalPrice * floorRatio;
  const price = Math.max(0, Math.round(
    floorPrice + (startPrice - floorPrice) * Math.exp(-tier.k * elapsedMonths)
  ));

  return {
    success: true,
    pricingMode: 'test',
    pricingFormula: 'peripheral_brand_tier',
    warning: TEST_WARNING,
    price,
    range: {
      min: Math.round(price * 0.9),
      max: Math.round(price * 1.1)
    }
  };
}

function createResult(price, pricingFormula, calculation = null) {
  const roundedPrice = Math.max(0, Math.round(price));
  return {
    success: true,
    pricingMode: 'test',
    pricingFormula,
    warning: TEST_WARNING,
    price: roundedPrice,
    range: {
      min: Math.round(roundedPrice * 0.9),
      max: Math.round(roundedPrice * 1.1)
    },
    ...(calculation ? { calculation } : {})
  };
}

function requireOriginalPrice(input) {
  const originalPrice = Number(input.originalPrice);
  if (!Number.isFinite(originalPrice) || originalPrice <= 0) {
    throw new TypeError('新品參考價必須大於 0。');
  }
  return originalPrice;
}

function calculateCpuAndMotherboardValuation(input) {
  if (input.category === 'cpu' && isLegacyIntelCoreCpuModel(input.model)) {
    throw new TypeError(UNSUPPORTED_MODEL_MESSAGE);
  }
  const originalPrice = requireOriginalPrice(input);
  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  const monthlyDecayRate = Number(getFormulaConfig(input).motherboard.monthlyDecayRate);
  return createResult(
    originalPrice * Math.exp(-monthlyDecayRate * elapsedMonths),
    'cpu_motherboard_exponential',
    { originalPrice, elapsedMonths, monthlyDecayRate }
  );
}

const intelCpuPricingProfiles = {
  i3_12_14: { k: 0.223, warrantyRate: 0.013, warrantyDecay: 'linear', marketRate: 0.001, postWarrantyRate: 0.021 },
  i5_12_13: { k: 0.139, warrantyRate: 0.005, extendedWarrantyRate: 0.003, warrantyDecay: 'linear', marketRate: 0.003, postWarrantyRate: 0.021 },
  i5_14_ultra: { k: 0.139, warrantyRate: 0.024, extendedWarrantyRate: 0.021, warrantyDecay: 'harmonic', marketRate: 0.003, postWarrantyRate: 0.021 },
  i7_12_ultra: { k: 0.108, warrantyRate: 0.022, extendedWarrantyRate: 0.0196, warrantyDecay: 'harmonic', marketRate: 0.004, postWarrantyRate: 0.0016 },
  i9_12_ultra: { k: 0.09, warrantyRate: 0.013, extendedWarrantyRate: 0.0078, warrantyDecay: 'linear', marketRate: 0.001, postWarrantyRate: 0.004 }
};

function getFormulaConfig(input = {}) {
  const stored = input.formulaConfig || {};
  return {
    conditionFactors: stored.conditionFactors || conditionFactors,
    peripheralBrandTiers: stored.peripheralBrandTiers || peripheralBrandTiers,
    motherboard: stored.motherboard || { monthlyDecayRate: 0.02 },
    intelProfiles: stored.intelProfiles || intelCpuPricingProfiles,
    amdGpu: stored.amdGpu || { baseMonthlyDecayRate: 0.020, generationFactor: 0.002, vramFactor: -0.0006 },
    nvidiaGpu: stored.nvidiaGpu || valuationFormulaRules.nvidiaGpu,
    ram: stored.ram || valuationFormulaRules.ram,
    generic: stored.generic || { maxMonths: 120, monthlyAgeRate: 0.008, minimumAgeFactor: 0.2 }
  };
}

function calculateWarrantyDecay(profile, warrantyRate, inWarrantyMonths) {
  if (profile.warrantyDecay !== 'harmonic') {
    return warrantyRate * inWarrantyMonths;
  }

  let decay = 0;
  const wholeMonths = Math.floor(inWarrantyMonths);
  for (let month = 1; month <= wholeMonths; month += 1) {
    decay += warrantyRate / month;
  }

  const partialMonth = inWarrantyMonths - wholeMonths;
  if (partialMonth > 0) {
    decay += (warrantyRate / (wholeMonths + 1)) * partialMonth;
  }
  return decay;
}

function isLegacyIntelCoreCpuModel(modelInput) {
  const model = String(modelInput || '').normalize('NFKC').toUpperCase();
  const match = model.match(/(?:^|[^A-Z0-9])(?:INTEL[\s-]+)?(?:CORE[\s-]+)?I[3579][\s-]*(\d{3,5})(?!\d)/);
  if (!match) return false;
  const digits = match[1];
  const firstTwo = Number(digits.slice(0, 2));
  const generation = digits.length === 3 ? 1
    : digits.length === 5 || (firstTwo >= 10 && firstTwo <= 19)
      ? firstTwo : Number(digits[0]);
  return generation >= 1 && generation <= 11;
}

function getIntelCpuPricingProfile(modelInput, formulaProfiles = intelCpuPricingProfiles) {
  const model = String(modelInput || '').normalize('NFKC').toUpperCase();
  const ultraMatch = model.match(/CORE\s*ULTRA\s*([3579])/);
  if (ultraMatch) {
    const tier = Number(ultraMatch[1]);
    if (tier === 5) return { id: 'i5_14_ultra', tier, generation: 'ultra', ...formulaProfiles.i5_14_ultra };
    if (tier === 7) return { id: 'i7_12_ultra', tier, generation: 'ultra', ...formulaProfiles.i7_12_ultra };
    if (tier === 9) return { id: 'i9_12_ultra', tier, generation: 'ultra', ...formulaProfiles.i9_12_ultra };
    return null;
  }

  const coreMatch = model.match(/(?:CORE\s*)?I([3579])[-\s]*(\d{4,5})/);
  if (!coreMatch) return null;
  const tier = Number(coreMatch[1]);
  const generation = Math.floor(Number(coreMatch[2]) / 1000);
  if (tier === 3 && generation >= 12 && generation <= 14) {
    return { id: 'i3_12_14', tier, generation, ...formulaProfiles.i3_12_14 };
  }
  if (tier === 5 && generation >= 12 && generation <= 13) {
    return { id: 'i5_12_13', tier, generation, ...formulaProfiles.i5_12_13 };
  }
  if (tier === 5 && generation >= 14) {
    return { id: 'i5_14_ultra', tier, generation, ...formulaProfiles.i5_14_ultra };
  }
  if (tier === 7 && generation >= 12) {
    return { id: 'i7_12_ultra', tier, generation, ...formulaProfiles.i7_12_ultra };
  }
  if (tier === 9 && generation >= 12) {
    return { id: 'i9_12_ultra', tier, generation, ...formulaProfiles.i9_12_ultra };
  }
  return null;
}

function calculateIntelCpuValuation(input) {
  const originalPrice = requireOriginalPrice(input);
  const profile = getIntelCpuPricingProfile(input.model, getFormulaConfig(input).intelProfiles);
  if (!profile) return null;

  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  const totalWarrantyMonths = Math.max(0, Number(input.totalWarrantyMonths) || 0);
  const inWarrantyMonths = Math.min(elapsedMonths, totalWarrantyMonths);
  const postWarrantyMonths = Math.max(elapsedMonths - totalWarrantyMonths, 0);
  const warrantyRate = totalWarrantyMonths >= 60 && profile.extendedWarrantyRate
    ? profile.extendedWarrantyRate
    : profile.warrantyRate;
  const warrantyDecay = calculateWarrantyDecay(profile, warrantyRate, inWarrantyMonths);
  const price = originalPrice
    * Math.exp(-profile.k)
    * Math.exp(-warrantyDecay)
    * Math.exp(-profile.marketRate * elapsedMonths)
    * Math.exp(-profile.postWarrantyRate * postWarrantyMonths);

  return createResult(price, 'intel_cpu_segment_decay', {
    originalPrice,
    elapsedMonths,
    totalWarrantyMonths,
    inWarrantyMonths,
    postWarrantyMonths,
    profile: profile.id,
    tier: profile.tier,
    generation: profile.generation,
    k: profile.k,
    warrantyRate,
    baseWarrantyRate: profile.warrantyRate,
    extendedWarrantyRate: profile.extendedWarrantyRate || null,
    warrantyDecayMode: profile.warrantyDecay,
    warrantyDecay,
    marketRate: profile.marketRate,
    postWarrantyRate: profile.postWarrantyRate
  });
}

function calculateAmdGpuValuation(input) {
  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  const pricing = input.gpuPricing || {};
  const generation = Number(pricing.generation);
  const vramGb = Number(pricing.vramGb);
  const originalPrice = Number(pricing.launchPriceNtd);
  const floorPrice = Number(pricing.floorPriceNtd);
  const latestGeneration = Number(pricing.latestGeneration);
  const landingCoefficient = Number(pricing.landingCoefficient);
  const marketFactor = Number(pricing.marketFactor);
  const values = [generation, vramGb, originalPrice, floorPrice, latestGeneration, landingCoefficient, marketFactor];
  if (values.some(value => !Number.isFinite(value)) || originalPrice <= 0 || floorPrice < 0) {
    throw new TypeError('AMD 顯示卡定價參數不完整。');
  }

  const gpuFormula = getFormulaConfig(input).amdGpu;
  const monthlyDecayRate = Number(gpuFormula.baseMonthlyDecayRate)
    + Number(gpuFormula.generationFactor) * (latestGeneration - generation)
    + Number(gpuFormula.vramFactor) * (vramGb - 8);
  const decayPrice = originalPrice
    * Math.exp(landingCoefficient)
    * Math.exp(-monthlyDecayRate * elapsedMonths);
  const price = Math.max(decayPrice, floorPrice) * (1 + marketFactor);
  return createResult(price, pricing.modelVersion || 'amd_dynamic_v9', {
    originalPrice,
    floorPrice,
    generation,
    vramGb,
    latestGeneration,
    landingCoefficient,
    monthlyDecayRate,
    marketFactor,
    elapsedMonths
  });
}

function isNvidiaGpuModel(model, manufacturer) {
  if (manufacturer === 'NVIDIA') return true;
  if (manufacturer === 'AMD') return false;
  return /(?:^|[^A-Z0-9])(?:NVIDIA|GEFORCE|RTX|GTX)(?:$|[^A-Z0-9]|\d)/
    .test(String(model || '').normalize('NFKC').toUpperCase());
}

function getNvidiaGpuPricingProfile(model, totalWarrantyMonths, profiles) {
  const normalized = String(model || '').normalize('NFKC').toUpperCase();
  const match = normalized.match(/(?:^|[^A-Z0-9])RTX[\s_-]*((?:30|40|50)(?:50|60|70|80|90))((?:[\s_-]*(?:TI|SUPER))*)(?![A-Z0-9])/);
  const months = Number(totalWarrantyMonths);
  if (!match || !Number.isFinite(months) || months < 0) return null;
  const series = match[1].slice(0, 2);
  const tier = match[1].slice(2);
  const variants = match[2].replace(/[\s_-]/g, '');
  const hasTi = variants.includes('TI');
  if (series === '50' && (variants.includes('SUPER') || (hasTi && !['60', '70'].includes(tier)))) return null;
  const modelKey = `50${tier}${hasTi && ['60', '70'].includes(tier) ? 'Ti' : ''}`;
  const profileSourceModel = `RTX 50${tier}${modelKey.endsWith('Ti') ? ' Ti' : ''}`;
  const profile = profiles[modelKey];
  const rates = Object.entries(profile?.warrantyRates || {})
    .map(([duration, rate]) => [Number(duration), Number(rate)])
    .sort((a, b) => a[0] - b[0]);
  if (rates.length < 2 || rates.some(([duration, rate]) => !Number.isFinite(duration) || !Number.isFinite(rate) || rate <= 0)) return null;
  const exactRate = profile.warrantyRates[months];
  let warrantyRate = Number(exactRate);
  if (exactRate === undefined) {
    const upperIndex = rates.findIndex(([duration]) => duration >= months);
    const lowerIndex = upperIndex === -1 ? rates.length - 2 : Math.max(0, upperIndex - 1);
    const [lowerMonths, lowerRate] = rates[lowerIndex];
    const [upperMonths, upperRate] = rates[lowerIndex + 1];
    const ratio = (months - lowerMonths) / (upperMonths - lowerMonths);
    // 已知年期之間線性插值；超出範圍以指數延伸，避免係數變為負數。
    warrantyRate = months < rates[0][0] || months > rates[rates.length - 1][0]
      ? lowerRate * Math.pow(upperRate / lowerRate, ratio)
      : lowerRate + (upperRate - lowerRate) * ratio;
  }
  if (!profile || !Number.isFinite(Number(profile.k)) || !Number.isFinite(warrantyRate)) return null;
  return {
    modelKey,
    profileSourceModel,
    estimatedModelProfile: series !== '50',
    k: Number(profile.k),
    warrantyRate,
    estimatedWarrantyRate: exactRate === undefined || (profile.estimatedWarrantyMonths || []).includes(months)
  };
}

function calculateNvidiaGpuValuation(input) {
  const profile = getNvidiaGpuPricingProfile(
    input.model, input.totalWarrantyMonths, getFormulaConfig(input).nvidiaGpu
  );
  if (!profile) return null;
  const originalPrice = requireOriginalPrice(input);
  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  const totalWarrantyMonths = Number(input.totalWarrantyMonths);
  const inWarrantyMonths = Math.min(elapsedMonths, totalWarrantyMonths);
  const price = originalPrice
    * Math.exp(-profile.k)
    * Math.exp(-profile.warrantyRate * inWarrantyMonths);
  const result = createResult(price,
    profile.estimatedModelProfile ? 'nvidia_rtx_proxy_warranty_decay' : 'nvidia_rtx50_warranty_decay', {
    originalPrice,
    elapsedMonths,
    totalWarrantyMonths,
    inWarrantyMonths,
    modelKey: profile.modelKey,
    profileSourceModel: profile.profileSourceModel,
    estimatedModelProfile: profile.estimatedModelProfile,
    k: profile.k,
    warrantyRate: profile.warrantyRate,
    estimatedWarrantyRate: profile.estimatedWarrantyRate
  });
  return {
    ...result,
    profileSourceModel: profile.profileSourceModel,
    estimatedModelProfile: profile.estimatedModelProfile
  };
}

function calculateRamValuation(input) {
  const originalPrice = requireOriginalPrice(input);
  const ramFormula = getFormulaConfig(input).ram;
  const elapsedMonths = Math.max(0, Math.floor(Number(input.elapsedMonths) || 0));
  // 圖中的 n=9 是使用九個月的示例；上限 g 應取實際已使用月數。
  let decaySum = 0;
  for (let month = 1; month <= elapsedMonths; month += 1) {
    decaySum += Number(ramFormula.monthlyDecayRate) / month;
  }
  const price = originalPrice * Math.exp(decaySum);
  return createResult(price, 'ram_sigma_decay', {
    originalPrice,
    elapsedMonths,
    decaySum
  });
}

function calculateTestValuation(input) {
  if (['mouse', 'keyboard'].includes(input.category)) {
    return calculatePeripheralValuation(input);
  }
  const formulaConfig = getFormulaConfig(input);
  const originalPrice = Number(input.originalPrice);
  const elapsedMonths = Math.max(0, Number(input.elapsedMonths) || 0);
  if (!Number.isFinite(originalPrice) || originalPrice <= 0) {
    throw new TypeError('新品參考價必須大於 0。');
  }

  // 僅供串接測試：正式公式完成後只需替換這個函式。
  const ageFactor = Math.max(Number(formulaConfig.generic.minimumAgeFactor), 1 - Math.min(elapsedMonths, Number(formulaConfig.generic.maxMonths)) * Number(formulaConfig.generic.monthlyAgeRate));
  const conditionFactor = formulaConfig.conditionFactors.good;
  const price = Math.max(0, Math.round(originalPrice * ageFactor * conditionFactor));

  return {
    success: true,
    pricingMode: 'test',
    pricingFormula: 'generic_test',
    warning: TEST_WARNING,
    price,
    range: {
      min: Math.round(price * 0.9),
      max: Math.round(price * 1.1)
    }
  };
}

function calculateValuation(input) {
  if (input.category === 'cpu') {
    if (isLegacyIntelCoreCpuModel(input.model)) throw new TypeError(UNSUPPORTED_MODEL_MESSAGE);
    return calculateIntelCpuValuation(input) || calculateCpuAndMotherboardValuation(input);
  }
  if (input.category === 'motherboard') {
    return calculateCpuAndMotherboardValuation(input);
  }
  if (input.category === 'gpu' && input.gpuPricing) {
    return calculateAmdGpuValuation(input);
  }
  if (input.category === 'gpu') {
    const nvidiaResult = calculateNvidiaGpuValuation(input);
    if (nvidiaResult) return nvidiaResult;
    throw new TypeError(UNSUPPORTED_MODEL_MESSAGE);
  }
  if (input.category === 'ram') {
    return calculateRamValuation(input);
  }
  return calculateTestValuation(input);
}

const DEFAULT_K_CRED = 5;
const DISCRETE_STEP_K = 0.015;
const DISCRETE_STEP_D = 0.002;
const DEFAULT_HALF_LIFE_DAYS = 180;
const DAY_MS = 24 * 60 * 60 * 1000;

function clamp(value, min, max) {
  return Math.max(min, Math.min(max, value));
}

/**
 * 計算時間衰減權重 w = 0.5^(deltaDays / halfLifeDays)
 * 預設半衰期 180 天；無日期時回傳 1（相容基準節點與手動輸入樣本）。
 */
function computeTimeDecayWeight(soldAt, referenceDate = new Date(), halfLifeDays = DEFAULT_HALF_LIFE_DAYS) {
  if (!soldAt) return 1;
  const soldMs = Date.parse(soldAt);
  const refMs = referenceDate instanceof Date ? referenceDate.getTime() : Date.parse(referenceDate);
  if (!Number.isFinite(soldMs) || !Number.isFinite(refMs) || !(halfLifeDays > 0)) return 1;
  const deltaDays = Math.max(0, (refMs - soldMs) / DAY_MS);
  return Math.pow(0.5, deltaDays / halfLifeDays);
}

/**
 * 依據同型號已知成交樣本反推連續指數折舊參數 V(t) = P0 * exp(-k - d * t)
 * 使用加權對數線性最小平方法 (WLS): ln(p_i / P0) = -k - d * t_i
 * 當樣本未指定 weight 或全部 weight = 1 時，精確等價於標準 OLS。
 */
function fitExponentialDecay(launchPrice, samples) {
  const n = samples.length;
  if (n < 2 || !(Number(launchPrice) > 0) || !Number.isFinite(Number(launchPrice))) {
    throw new RangeError('需要有效原價及至少兩筆成交樣本');
  }
  const xs = samples.map(s => Number(s.elapsedMonths));
  const ys = samples.map(s => Math.log(Number(s.price) / Number(launchPrice)));
  const ws = samples.map(s => (s.weight === undefined || s.weight === null ? 1 : Number(s.weight)));
  if (!xs.every(month => Number.isFinite(month) && month >= 0) || !ys.every(Number.isFinite)) {
    throw new RangeError('成交樣本需要非負使用月數及正成交價');
  }
  if (!ws.every(w => Number.isFinite(w) && w > 0)) {
    throw new RangeError('成交樣本權重需為正數');
  }
  const totalWeight = ws.reduce((a, b) => a + b, 0);
  const meanX = xs.reduce((acc, x, i) => acc + ws[i] * x, 0) / totalWeight;
  const meanY = ys.reduce((acc, y, i) => acc + ws[i] * y, 0) / totalWeight;
  let num = 0;
  let den = 0;
  for (let i = 0; i < n; i += 1) {
    num += ws[i] * (xs[i] - meanX) * (ys[i] - meanY);
    den += ws[i] * (xs[i] - meanX) ** 2;
  }
  if (den === 0) throw new RangeError('成交樣本需涵蓋不同月份');
  const slope = num / den;
  const intercept = meanY - slope * meanX;
  return { k: -intercept, d: -slope };
}

/**
 * 計算動態信度權重 Z、混合估價與 ±10%～±20% 浮動區間
 */
function blendWithUncertainty({
  formulaPrice,
  marketPrice = null,
  sampleCount = 0,
  marketStdDev = 0,
  kCred = DEFAULT_K_CRED
}) {
  const n = Math.max(0, Number(sampleCount) || 0);
  const z = n > 0 ? n / (n + kCred) : 0;
  const rawPrice = (marketPrice !== null && n > 0)
    ? z * marketPrice + (1 - z) * formulaPrice
    : formulaPrice;
  const price = Math.max(0, Math.round(rawPrice));

  const cv = (marketPrice && marketPrice > 0) ? (marketStdDev / marketPrice) : 0;
  const radius = clamp(0.10 + 0.10 * (1 - z) + 0.5 * cv * z, 0.10, 0.20);

  return {
    price,
    range: {
      min: Math.round(price * (1 - radius)),
      max: Math.round(price * (1 + radius))
    },
    z: Number(z.toFixed(4)),
    formulaWeight: Number((1 - z).toFixed(4)),
    radius: Number(radius.toFixed(4))
  };
}

function enrichProxyMeta(item, fallbackCategory = null) {
  const inferred = extractHardwareTaxonomy({
    category: item.category || fallbackCategory,
    model: item.model,
    manufacturer: item.manufacturer,
    series: item.series,
    gen: item.gen,
    vramGb: item.vramGb
  });
  return {
    chipVendor: item.chipVendor ?? inferred.chipVendor,
    chipFamily: item.chipFamily ?? inferred.chipFamily,
    gen: Number.isFinite(Number(item.gen)) ? Number(item.gen) : inferred.gen,
    launchPrice: Number(item.launchPrice)
  };
}

/**
 * 三層分層代理選取：
 * 1. 同晶片家族優先（跨板卡廠，例如 ASUS RTX 4070 可借用 MSI RTX 4070 或同晶片彙總）
 * 2. 同晶片陣營／平台之同世代次之（嚴禁跨陣營污染，例如 NVIDIA 不借 AMD）
 * 3. 同陣營最近世代且原價最接近者
 */
function selectColdStartProxy(target, catalog) {
  const targetMeta = enrichProxyMeta(target, target.category);
  const candidates = catalog
    .filter(item => item && item.model !== target.model && Number(item.launchPrice) > 0)
    .map(item => ({ item, meta: enrichProxyMeta(item, target.category) }))
    .filter(({ meta }) => {
      if (targetMeta.chipVendor && meta.chipVendor && targetMeta.chipVendor !== meta.chipVendor) {
        return false;
      }
      return true;
    });

  if (!candidates.length) return undefined;

  const sameChipFamily = ({ meta }) => Boolean(targetMeta.chipFamily && meta.chipFamily && meta.chipFamily === targetMeta.chipFamily);
  const sameGen = ({ meta }) => Number.isFinite(meta.gen) && Number.isFinite(targetMeta.gen) && meta.gen === targetMeta.gen;
  const generationDistance = ({ meta }) => Number.isFinite(meta.gen) && Number.isFinite(targetMeta.gen)
    ? Math.abs(meta.gen - targetMeta.gen) : Infinity;
  const priceDistance = ({ meta }) => Number.isFinite(meta.launchPrice) && Number.isFinite(targetMeta.launchPrice)
    ? Math.abs(meta.launchPrice - targetMeta.launchPrice) : Infinity;

  candidates.sort((a, b) =>
    Number(sameChipFamily(b)) - Number(sameChipFamily(a)) ||
    Number(Boolean(b.item.isChipFamilyAggregate)) - Number(Boolean(a.item.isChipFamilyAggregate)) ||
    Number(sameGen(b)) - Number(sameGen(a)) ||
    generationDistance(a) - generationDistance(b) ||
    priceDistance(a) - priceDistance(b)
  );
  return candidates[0].item;
}

/**
 * 零成交冷啟動：分層代理選取（同晶片優先 → 同陣營同世代次之）
 * 並套用 Agent 1 離散微調檔位 [-2, -1, 0, +1, +2]
 */
function coldStartEstimate({ target, catalog, agent1Level = 0 }) {
  const clampedLevel = clamp(Math.round(agent1Level), -2, 2);

  const proxy = selectColdStartProxy(target, catalog);
  if (!proxy) throw new RangeError('資料庫必須至少有一款可參考的代理型號');

  const proxyParams = fitExponentialDecay(proxy.launchPrice, proxy.samples);
  const k = proxyParams.k + clampedLevel * DISCRETE_STEP_K;
  const d = proxyParams.d + clampedLevel * DISCRETE_STEP_D;

  return {
    proxyModel: proxy.model,
    proxyGen: proxy.gen,
    k,
    d,
    estimateAtMonth(t) {
      const formulaPrice = target.launchPrice * Math.exp(-k - d * t);
      return blendWithUncertainty({ formulaPrice, marketPrice: null, sampleCount: 0 });
    }
  };
}

/**
 * 排程自動修正公式（含 10% 二手雜訊容忍帶 Deadband）
 */
function calibrateWithDeadband({
  currentDecayRate,
  formulaPrice,
  marketPrice,
  sampleCount,
  minSamples = 5,
  deadband = 0.10,
  learningRate = 0.08,
  maxNetError = 0.15
}) {
  if (sampleCount < minSamples) {
    return { updated: false, decayRate: currentDecayRate, reason: '樣本數不足' };
  }
  if (!Number.isFinite(marketPrice) || marketPrice <= 0) {
    throw new RangeError('市場價格須為正數');
  }
  const error = (formulaPrice - marketPrice) / marketPrice;
  if (Math.abs(error) <= deadband) {
    return { updated: false, decayRate: currentDecayRate, error, reason: '落於 10% 二手浮動容忍帶內，不修正' };
  }
  const netError = Math.sign(error) * Math.min(Math.abs(error) - deadband, maxNetError);
  const decayRate = Math.max(0.0005, Number((currentDecayRate + learningRate * netError).toFixed(6)));
  return { updated: true, decayRate, error, netError };
}

module.exports = {
  DEFAULT_HALF_LIFE_DAYS,
  computeTimeDecayWeight,
  selectColdStartProxy,
  fitExponentialDecay,
  blendWithUncertainty,
  coldStartEstimate,
  calibrateWithDeadband,
  TEST_WARNING,
  UNSUPPORTED_MODEL_MESSAGE,
  calculateValuation,
  calculateTestValuation,
  calculateCpuAndMotherboardValuation,
  calculateIntelCpuValuation,
  isLegacyIntelCoreCpuModel,
  getIntelCpuPricingProfile,
  calculateAmdGpuValuation,
  calculateNvidiaGpuValuation,
  getNvidiaGpuPricingProfile,
  isNvidiaGpuModel,
  calculateRamValuation,
  calculatePeripheralValuation,
  getPeripheralBrandTier
};
