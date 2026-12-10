const { normalizeSearchKeyword } = require('../utils/search-keyword');
const { PLATFORM_IDS } = require('../scrapers');
const { getDailyMarketData } = require('./market-cache');
const { getUsdNtdRate } = require('./exchange-rate');
const { searchUsedProducts, SOURCES: USED_SOURCES } = require('./used-search');
const { matchesComputerSearch, rutenCondition } = require('./computer-product');
const { classifyProductCondition } = require('./product-condition');
const policy = require('../../public/market-search-policy');
const { checkPrices } = require('./price-reference');

// 'intel i5-12400' arrives as 'inteli5-12400'; stores and forums search better for the model alone,
// and the three spellings then share one cache entry and one result list.
function withoutBrandPrefix(keyword) {
  const stripped = keyword.replace(/^(?:intel(?:core)?|英特爾|amd|超微|nvidia|輝達|geforce)/i, '');
  return stripped && stripped !== keyword && ['model', 'computer'].includes(policy.intent(stripped).kind) ? stripped : keyword;
}

// Every listing is either new or used, so the 新品 and 二手 views always add up to 全部. A listing marked both
// ('全新拆機') is not retail-new and counts as used; retailers' 福利品 count as used too.
function isUsedListing(item) {
  if (item?.platform === '露天') return rutenCondition(item) === 'used';
  return Object.prototype.hasOwnProperty.call(USED_SOURCES, item?.source)
    || ['used', 'conflict'].includes(classifyProductCondition(item));
}

function matchesConditionFilter(item, condition) {
  if (condition === 'used') return isUsedListing(item);
  if (condition === 'new') return !isUsedListing(item);
  return true;
}

const SYNONYM_GROUPS = Object.freeze([
  ['w11', 'win11', 'windows11', 'windows 11'],
  ['w10', 'win10', 'windows10', 'windows 10'],
  ['筆電', '筆記型電腦', '筆記本', 'laptop', 'notebook'],
  ['主機', '桌機', '桌上型電腦', '套裝機', 'desktop', 'pc']
]);

function splitWords(value, pattern = /[\s,]+/) {
  return String(value || '').split(pattern).filter(Boolean);
}

function expandExcludeWords(words) {
  const expanded = [...words];
  const lowerWords = new Set(expanded.map((word) => word.toLowerCase()));
  SYNONYM_GROUPS.forEach((group) => {
    if (group.some((synonym) => lowerWords.has(synonym))) {
      group.forEach((synonym) => {
        if (!lowerWords.has(synonym)) {
          expanded.push(synonym);
          lowerWords.add(synonym);
        }
      });
    }
  });
  return expanded;
}

function parsePrice(price) {
  if (!price) return Infinity;
  const digits = String(price).replace(/[^0-9]/g, '');
  return digits ? parseInt(digits, 10) : Infinity;
}

function hasPlausibleYahooMiniPcPrice(item) {
  if (!/yahoo/i.test(item?.platform || '') || !/迷你(?:桌機|電腦)/i.test(item?.name || '')) return true;
  const price = parsePrice(item.price);
  return price >= 1500 && price <= 100000;
}

function extractGpuFamily(keyword) {
  const normalized = normalizeSearchKeyword(keyword).toUpperCase();
  const match = normalized.match(/(?<!\d)(?:RTX|RX)?([3-9]\d{3})(?:TI|SUPER)?(?!\d)/);
  return match ? match[1] : null;
}

function isGpuProductName(name) {
  return /RTX|GEFORCE|RADEON|GRAPHIC|VIDEO|GPU|顯示卡|顯卡/i.test(name);
}

function matchesGpuFamily(name, family) {
  const normalizedName = String(name || '').normalize('NFKC').toUpperCase();
  const familyPattern = new RegExp(`(?<!\\d)${family}(?:\\s*(?:TI|SUPER))?(?!\\d)`);
  return familyPattern.test(normalizedName) && isGpuProductName(normalizedName);
}

function filterSearchResults(products, options) {
  const includeWords = splitWords(options.include);
  const excludeWords = expandExcludeWords(splitWords(options.exclude, /[\s,，]+/));
  const categoryWords = splitWords(options.categories, ',');

  const filtered = products.filter((item) => {
    const name = String(item?.name || '').toLowerCase();
    if (!matchesComputerSearch(item, options.keyword, { precise: Boolean(options.precise) }) || !hasPlausibleYahooMiniPcPrice(item)) return false;
    const amount = String(item.price ?? '').normalize('NFKC');
    if (/\d[\d,]*\s*(?:元)?\s*[-~～至/]\s*(?:NT\$?|\$)?\s*\d/.test(amount)
      || /面議|議價|起標|價格浮動/.test(amount) || !Number.isFinite(parsePrice(item.price))) return false;
    if (/已售出|售完|已成交|已下架|停賣/.test(name)) return false;
    const includeMatch = includeWords.length === 0
      || includeWords.every((word) => name.includes(word.toLowerCase()));
    const excludeMatch = excludeWords.length === 0
      || !excludeWords.some((word) => name.includes(word.toLowerCase()));
    const categoryMatch = categoryWords.length === 0
      || categoryWords.some((word) => name.includes(word.toLowerCase()));
    return includeMatch && excludeMatch && categoryMatch;
  });

  return filtered.sort((left, right) => parsePrice(left.price) - parsePrice(right.price));
}

async function convertUsdProducts(products, getRate = getUsdNtdRate) {
  const usdProducts = products.map((item) => {
    if (!item || (item.currency !== 'USD' && !/newegg/i.test(item.platform || ''))) return item;
    const sourcePrice = item.originalPrice || item.price;
    const match = String(sourcePrice || '').match(/(?:USD\s*)?\$?\s*([\d,]+(?:\.\d{1,2})?)/i);
    const usd = match ? Number(match[1].replace(/,/g, '')) : NaN;
    if (!Number.isFinite(usd) || usd <= 0) return item;
    return {
      ...item,
      currency: 'USD',
      originalPrice: `USD $${usd.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
    };
  });
  if (!usdProducts.some((item) => item?.currency === 'USD' && item.originalPrice)) return products;

  let exchange;
  try {
    exchange = await getRate();
  } catch (error) {
    console.warn(`[市價查詢] 美元商品暫時無法換算：${error.message}`);
    return usdProducts;
  }

  return usdProducts.map((item) => {
    if (item?.currency !== 'USD' || !item.originalPrice) return item;
    const match = String(item.originalPrice).match(/USD\s*\$\s*([\d,]+(?:\.\d{1,2})?)/i);
    const usd = match ? Number(match[1].replace(/,/g, '')) : NaN;
    if (!Number.isFinite(usd) || usd <= 0) return item;
    const priceNtd = Math.round(usd * exchange.rate);
    return {
      ...item,
      price: String(priceNtd),
      priceNtd,
      exchangeRate: exchange.rate,
      exchangeRateFetchedAt: exchange.fetchedAt,
      exchangeRateQuoteDate: exchange.quoteDate,
      exchangeRateStale: Boolean(exchange.stale),
      exchangeRateSource: exchange.source,
      exchangeRateSourceUrl: exchange.sourceUrl
    };
  });
}

async function searchProductsWithMeta(options, dependencies = {}) {
  const normalizedOptions = {
    ...options,
    keyword: withoutBrandPrefix(normalizeSearchKeyword(options.keyword))
  };
  const requestedPlatforms = Array.isArray(normalizedOptions.platforms)
    ? normalizedOptions.platforms
    : String(normalizedOptions.platforms || 'all').split(',');
  const condition = ['new', 'used'].includes(normalizedOptions.condition) ? normalizedOptions.condition : 'all';
  const platforms = PLATFORM_IDS
    .filter(platform => platform !== 'coolpc')
    .filter(platform => requestedPlatforms.includes('all') || requestedPlatforms.includes(platform));
  normalizedOptions.platforms = platforms;
  const usedPlatforms = condition === 'new' ? [] : Object.keys(USED_SOURCES).filter(id => requestedPlatforms.includes('all') || requestedPlatforms.includes(id));
  // A precise model search asks the stores for both spellings ('i5-12400' and 'i512400') and merges the
  // listings; the user's own spelling stays first, and a failed extra spelling only loses its own listings.
  // A series computer search ('i7桌電') always does, so Core Ultra 7 desktops come back in a normal search too.
  const allSpellings = normalizedOptions.precise || policy.intent(normalizedOptions.keyword).target?.kind === 'series';
  // A normal search for a part the price chart can draw also asks for the other spelling ('R5-5600X'), but only the
  // chart uses those listings: the chart is the precise one while the listing cards stay those of the user's spelling.
  const chartOnlySpellings = !allSpellings && Boolean(marketChartTarget(normalizedOptions.keyword));
  const queries = allSpellings || chartOnlySpellings ? policy.storeQueries(normalizedOptions.keyword) : [normalizedOptions.keyword];
  const retailFor = async keyword => {
    if (!platforms.length && !dependencies.getMarketData && !dependencies.scrapePlatforms) return { products: [], meta: null };
    return dependencies.getMarketData
      ? dependencies.getMarketData(keyword, platforms, { forceRefresh: normalizedOptions.forceRefresh === true })
      : dependencies.scrapePlatforms
        ? { products: await dependencies.scrapePlatforms(keyword, platforms), meta: null }
        : getDailyMarketData(keyword, platforms, { forceRefresh: normalizedOptions.forceRefresh === true });
  };
  const usedFor = (keyword, ids) => (dependencies.searchUsedProducts || searchUsedProducts)({ ...normalizedOptions, keyword, platforms: ids });
  const retail = async () => {
    const [first, ...extra] = await Promise.allSettled(queries.map(retailFor));
    if (first.status === 'rejected') throw first.reason;
    return { ...first.value, primary: first.value.products,
      products: [...first.value.products, ...extra.flatMap(result => result.status === 'fulfilled' ? result.value.products : [])] };
  };
  const used = async () => {
    if (!usedPlatforms.length) return { data: [], meta: { sourceStatus: {} } };
    // Send only the original keyword to sources with more expensive discovery.
    const extraPlatforms = usedPlatforms.filter(id => !['carousell', 'mobile01'].includes(id));
    const [first, ...extra] = await Promise.allSettled([usedFor(queries[0], usedPlatforms),
      ...(extraPlatforms.length ? queries.slice(1).map(keyword => usedFor(keyword, extraPlatforms)) : [])]);
    if (first.status === 'rejected') throw first.reason;
    return { ...first.value, primary: first.value.data,
      data: [...first.value.data, ...extra.flatMap(result => result.status === 'fulfilled' ? result.value.data : [])] };
  };
  const [retailResult, usedResult] = await Promise.allSettled([retail(), used()]);
  if (retailResult.status === 'rejected' && !usedPlatforms.length) throw retailResult.reason;
  if (usedResult.status === 'rejected' && !platforms.length) throw usedResult.reason;
  const marketData = retailResult.status === 'fulfilled' ? retailResult.value : { products: [], meta: null };
  const usedData = usedResult.status === 'fulfilled' ? usedResult.value : { data: [], meta: { sourceStatus: {} } };
  const lifecycle = dependencies.lifecycle || require('./market-lifecycle').getMarketLifecycle();
  const lifecycleOptions = { ...options, keyword: normalizedOptions.keyword };
  lifecycle.observeUsed?.(lifecycleOptions, usedData.data, usedData.meta?.sourceStatus || {});
  // The cards keep what this mode (precise on or off) found before; the chart reads what either mode kept, so its
  // precise single-part samples are the same set whichever way the switch is.
  const retained = lifecycle.retained(lifecycleOptions);
  const chartRetained = marketChartTarget(normalizedOptions.keyword)
    ? [true, false].flatMap(precise => lifecycle.retained({ ...lifecycleOptions, precise })) : [];
  // Listings the cards may show: this mode's kept rows and what the search found (only the user's own spelling when
  // the other spelling was asked for the chart alone).
  const cardKeys = new Set([...retained, ...(chartOnlySpellings ? [...(marketData.primary || []), ...(usedData.primary || [])]
    : [...marketData.products, ...usedData.data])].map(listingKey));
  const forCards = item => cardKeys.has(listingKey(item));
  // Newegg 暫時不顯示：之前保留或快取的 Newegg 商品也一併略過。露天一次列出好幾種配置的電腦（'七代/六代'）也略過。
  const candidates = [...new Map([...retained, ...chartRetained, ...marketData.products, ...usedData.data]
    .filter(item => !/newegg/i.test(item?.platform || '') && !(item?.platform === '露天' && rutenCondition(item) === 'excluded'))
    .map(item => [item.url, item])).values()];
  const relevant = filterSearchResults(candidates, normalizedOptions);
  lifecycle.trackQuery(lifecycleOptions, relevant.filter(forCards));
  const checked = await lifecycle.filter(relevant, { touch: !options.maintenance });
  if (!dependencies.lifecycle) require('./market-cache').removeMarketProducts(checked.hidden);
  // An unconfirmed row is only shown while a source still lists it; retained-only rows need a confirmed check.
  const listed = new Set([...marketData.products, ...usedData.data].map(item => item.url));
  const shown = checked.products.filter(item => item.availability !== 'unknown' || listed.has(item.url));
  const products = await convertUsdProducts(shown, dependencies.getUsdNtdRate || getUsdNtdRate);
  const sourceStatus = { ...(usedData.meta?.sourceStatus || {}) };
  for (const [source, count] of Object.entries(checked.failures)) {
    sourceStatus[source] = { ...sourceStatus[source], name: sourceStatus[source]?.name || source, status: 'partial', verificationFailed: count,
      message: `${count} 筆商品狀態無法確認，已暫時隱藏` };
  }
  if (retailResult.status === 'rejected') sourceStatus.retail = { name: '購物通路', status: 'unavailable', count: 0, message: '購物通路暫時無法讀取' };
  if (usedResult.status === 'rejected') sourceStatus.used = { name: '二手刊登', status: 'unavailable', count: 0, message: '二手刊登暫時無法讀取' };
  const seen = new Set();
  const matched = filterSearchResults(products, normalizedOptions).filter(item => {
    const key = item.url || `${item.platform}:${item.name}:${item.price}`;
    if (seen.has(key)) return false;
    seen.add(key); return true;
  });
  // The price check sees every matched listing before the 新品/二手 split, so all three views judge alike.
  const cardMatched = matched.filter(forCards);
  const priced = normalizedOptions.precise
    ? checkPrices(cardMatched, normalizedOptions.keyword, priceCheckOptions(dependencies))
    : { kept: cardMatched, outliers: [], reference: null };
  const chart = chartListingKeys(matched, normalizedOptions, dependencies);
  const data = priced.kept.filter(item => matchesConditionFilter(item, condition));
  const chartListings = matched.filter(item => !forCards(item) && chart?.has(listingKey(item)) && matchesConditionFilter(item, condition));
  const forPage = item => ({ ...item, ...(item.platform === '露天' ? { usedListing: isUsedListing(item) } : {}),
    chartEligible: Boolean(chart?.has(listingKey(item))) });
  const priceOutliers = priced.outliers.filter(item => matchesConditionFilter(item, condition));
  for (const id of usedPlatforms) {
    if (!sourceStatus[id]) continue;
    const status = sourceStatus[id];
    const count = data.filter(item => item.source === id).length;
    sourceStatus[id] = { ...status, count,
      filtered: (status.filtered || 0) + Math.max(0, (status.count || 0) - count),
      status: status.status === 'ok' && !count ? 'empty' : status.status,
      message: status.status === 'ok' && !count ? '沒有符合共同搜尋條件的商品' : status.message };
  }
  return {
    // 頁面圖表用這個旗標分新品／二手，露天才不會整個被當成二手；chartEligible 標出可以畫進圖表的單一零件。
    // chart.listings 是只給圖表用、不顯示成卡片的商品（一般搜尋另一種寫法找到的）。
    data: data.map(forPage),
    meta: { ...marketData.meta, mode: 'unified', condition, sourceStatus, priceOutliers, priceReference: priced.reference,
      chart: { target: chart ? marketChartTarget(normalizedOptions.keyword) : null, listings: chartListings.map(forPage) },
      updatedAt: Math.max(Number(marketData.meta?.updatedAt) || 0, Number(usedData.meta?.updatedAt) || 0) || Date.now(),
      retailUpdatedAt: marketData.meta?.updatedAt || null, liveListings: usedPlatforms.length > 0 }
  };
}

async function searchProducts(options, dependencies = {}) {
  return (await searchProductsWithMeta(options, dependencies)).data;
}

function listingKey(item) {
  return item.url || `${item.platform}:${item.name}:${item.price}`;
}

function priceCheckOptions(dependencies = {}) {
  return { priceOf: item => parsePrice(item.priceNtd ?? item.price), isUsed: isUsedListing,
    fromUsedSource: item => Object.prototype.hasOwnProperty.call(USED_SOURCES, item?.source), ...dependencies.priceReferences };
}

// The price chart draws one part only: a CPU or GPU model ('i5-14400', 'R5 5600X', 'RTX 5090'), a DDR generation with a
// capacity ('DDR5 32G') or a motherboard chipset ('B760M'). A category word alone ('CPU', 'DDR5') names no part.
function marketChartTarget(keyword) {
  const target = policy.intent(keyword);
  if (target.kind === 'model' && ['part_cpu', 'part_gpu'].includes(target.category)) return target.category;
  if (target.kind === 'part' && target.category === 'part_ram' && target.spec?.ddr && target.spec?.ramGb) return 'part_ram';
  if (target.kind === 'part' && target.category === 'part_motherboard' && target.spec?.chipset) return 'part_motherboard';
  return null;
}

// The chart always uses the precise single-part rules and price check, whatever the precise switch says, so it never
// mixes in neighbouring models ('i5-14400F'), computers, bundles or accessories. It only picks from listings already found.
// The precise switch also adds the suggested exclude words to the request, so the chart always applies them itself.
function chartListingKeys(items, options, dependencies = {}) {
  if (!marketChartTarget(options.keyword)) return null;
  const exclude = [options.exclude || '', ...policy.suggestedExcludes(options.keyword)].join(' ').trim();
  const precise = filterSearchResults(items, { ...options, exclude, precise: true });
  return new Set(checkPrices(precise, options.keyword, priceCheckOptions(dependencies)).kept.map(listingKey));
}

// A saved search is judged again by the current rules before its chart is drawn.
function marketChartFlags(items, { keyword, exclude = '' } = {}, dependencies = {}) {
  const options = { keyword: withoutBrandPrefix(normalizeSearchKeyword(keyword)), exclude };
  const listings = (Array.isArray(items) ? items : []).filter(item => item && typeof item === 'object');
  const chart = chartListingKeys(listings, options, dependencies);
  return { target: chart ? marketChartTarget(options.keyword) : null, eligible: listings.map(item => Boolean(chart?.has(listingKey(item)))) };
}

module.exports = {
  SYNONYM_GROUPS,
  normalizeSearchKeyword,
  expandExcludeWords,
  parsePrice,
  filterSearchResults,
  extractGpuFamily,
  matchesGpuFamily,
  convertUsdProducts,
  searchProducts,
  searchProductsWithMeta,
  marketChartTarget,
  marketChartFlags
};
