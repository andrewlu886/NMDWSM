const axios = require('axios');
const cheerio = require('cheerio');
const path = require('node:path');
const { isComputerProduct, matchesComputerSearch } = require('./computer-product');
const policy = require('../../public/market-search-policy');
const { createDailyPttSearch, isRecentPttArticle } = require('./ptt-market-cache');
const { mobile01Url, searchMobile01Catalog, withoutBaitModels } = require('./mobile01-market');

const SOURCES = Object.freeze({
  ptt: 'PTT 硬體版',
  carousell: '旋轉拍賣', 'yahoo-auction': 'Yahoo 拍賣', mobile01: 'Mobile01 小惡魔市集'
});
const SOURCE_HOSTS = Object.freeze({
  ptt: 'www.ptt.cc',
  carousell: 'tw.carousell.com', 'yahoo-auction': 'tw.bid.yahoo.com'
});
const SOLD = /已售出|已售|售出|售完|售罄|售畢|已賣出|已成交|暫售|已預訂|已保留|交易中|已下架|停售|停賣|撤售|\bsold(?:\s*out)?\b|\breserved\b|\bpending\b/i;
const NEW = /全新|新品|未拆封|未使用|新貨|全新品|\bbrand\s*new\b/i;
const USED = /二手|中古|拆機|自用|使用過|使用中|正常使用|過保|非全新|良品|有使用痕跡|換下|拆下|拆封使用|已拆封|狀況良好|\bused\b|\bpre.?owned\b/i;
const VARIABLE_PRICE = /議價|面議|可優惠|可小議|價格另議|價格可議|價格浮動|私訊報價|私訊詢價|一元起標|競標|出價|依規格|選規格|多款價格|價格區間|\bstarting\s+at\b/i;
const NOT_A_SALE = /回收|囘收|收購|置換|換購|求購|徵求|徵收/;
// Mobile01 descriptions refuse bargaining ('恕不議價', '議價不回') or send fussy buyers elsewhere ('在意外觀請購買新品');
// those phrases state a fixed price and a used item, so they are removed before the price and new-item checks.
const MOBILE01_NEGATIONS = /(?:恕|謝絕|婉拒)?不(?:接受)?(?:議價|二價|殺價|講價|小議)|議價(?:不回|勿擾|免問|勿來)|謝絕議價|請(?:改)?(?:購買|買)新品|非新品/g;
// A used part may come with a brand-new accessory ('盒裝含全新風扇'); that describes the extra, not the part itself.
const MOBILE01_NEW_EXTRAS = /(?:含|附|送|贈|加送|附贈|搭配|配|[+＋])[^，,。；;\s]{0,4}全新(?:的)?(?:原廠)?(?:風扇|塔扇|散熱器|散熱膏|散熱片|塔散|水冷|擋板|檔板|背板|螺絲|配件|線材|電源線|排線|包裝|外盒|盒子|紙盒|說明書|貼紙|支架)/g;
const HEADERS = {
  'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/125.0 Safari/537.36',
  'Accept-Language': 'zh-TW,zh;q=0.9'
};
const DETAIL_LIMIT = 12;

function plain(value) {
  return String(value || '').normalize('NFKC').replace(/\s+/g, ' ').trim();
}
function compact(value) { return plain(value).toLowerCase().replace(/[\s\-_]+/g, ''); }
function matchesKeyword(name, keyword, precise = false) {
  const title = compact(name);
  if (precise) return title.includes(compact(keyword));
  return plain(keyword).split(/\s+/).filter(Boolean).every(word => title.includes(compact(word)));
}
function sold(text) { return SOLD.test(plain(text).replace(/尚未售出|未售出|未售/g, '')); }
function textHtml(value) { return plain(cheerio.load(String(value || ''))('body').text()); }
function fixedPrice(value) {
  const text = plain(value);
  const amounts = [...text.matchAll(/(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?/g)];
  if (amounts.length !== 1) return null;
  if (VARIABLE_PRICE.test(text) || /\d[\d,]*\s*(?:元|\$)?\s*[-~～至/]\s*(?:NT\$?)?\s*\d/i.test(text)) return null;
  const numbers = [...text.matchAll(/(?:NT\$?|\$|售價[:：]?|價格[:：]?)\s*([\d,]+(?:\.\d+)?)|^([\d,]+(?:\.\d+)?)\s*(?:元)?$/gi)]
    .map(match => Number((match[1] || match[2]).replace(/,/g, '')));
  return numbers.length === 1 && Number.isSafeInteger(numbers[0]) && numbers[0] > 0 ? numbers[0] : null;
}
function safeUrl(source, value) {
  if (source === 'mobile01') return mobile01Url(value);
  try {
    const url = new URL(value, `https://${SOURCE_HOSTS[source]}`);
    if (url.protocol !== 'https:' || url.hostname !== SOURCE_HOSTS[source] || url.username || url.password) return null;
    const validPath = { ptt: /^\/bbs\/HardwareSale\/M\.[\w.]+\.html$/,
      carousell: /^\/p\/[^/]+\/?$/, 'yahoo-auction': /^\/item\/\d+\/?$/ }[source];
    if (!validPath?.test(url.pathname)) return null;
    url.search = '';
    url.hash = '';
    return url.href;
  } catch (_) { return null; }
}
function eligible(item, keyword, exclude = '', precise = false) {
  if (!item) return false;
  // Model, computer and part searches, and precise searches, use the same matcher as the shopping platforms,
  // so a used listing passes exactly when the same title would pass from a retailer ('intel i5-12400' = 'i5-12400').
  const sameAsRetail = precise || ['model', 'computer', 'part'].includes(policy.intent(keyword).kind);
  if (!(sameAsRetail ? matchesComputerSearch(item, keyword, { precise }) : matchesKeyword(item.name, keyword, precise))) return false;
  const title = plain(item.name), context = `${title} ${plain(item.evidence)}`;
  if (item.source === 'mobile01' && !matchesMobile01(item, keyword)) return false;
  // Mobile01 stock comes from the listing's own 庫存 field and sold-out banner, so a description that says
  // '已售出一組，目前剩一組' or '售出後恕不退貨' does not mean the listing is gone; only its title is checked.
  const soldText = item.source === 'mobile01' ? title : context;
  const terms = item.source === 'mobile01' ? context.replace(MOBILE01_NEGATIONS, ' ').replace(MOBILE01_NEW_EXTRAS, ' ') : context;
  if (!isComputerProduct(item) || sold(soldText) || VARIABLE_PRICE.test(terms) || NOT_A_SALE.test(title)) return false;
  if (!/筆電|筆記型|主機|電腦|laptop|desktop|notebook/i.test(title) && /rtx|gtx|rx/i.test(title)) {
    const models = [...title.matchAll(/(?<!\d)([3-9]\d{3})(?!\d)/g)].map(match => match[1]);
    if (new Set(models).size > 1) return false;
  }
  if (NEW.test(terms.replace(/幾乎全新|非全新/g, ''))) return false;
  if (!item.usedCondition && !USED.test(context)) return false;
  if (plain(exclude).split(/[\s,，]+/).filter(Boolean).some(word => compact(title).includes(compact(word)))) return false;
  return Boolean(safeUrl(item.source, item.url)) && Number.isSafeInteger(item.price) && item.price > 0;
}
function listing(source, name, price, url, extra = {}) {
  return { source, platform: SOURCES[source], name: plain(name), price, url: safeUrl(source, url), ...extra };
}
function verified(source, name, price, url, extra = {}) {
  return listing(source, name, price, url, { verified: true, verifiedAt: Date.now(), ...extra });
}
async function get(url, timeout = 10000, signal) {
  return (await axios.get(url, { headers: HEADERS, timeout, signal, maxRedirects: 3, responseType: 'text', maxContentLength: 12 * 1024 * 1024 })).data;
}
async function checkedMap(values, task, concurrency = 3, signal) {
  let cursor = 0, failures = 0;
  const items = [];
  await Promise.all(Array.from({ length: Math.min(concurrency, values.length) }, async () => {
    while (cursor < values.length) {
      const value = values[cursor++];
      if (signal?.aborted) { failures += 1; continue; }
      try { const result = await task(value); if (result) items.push(result); } catch (_) { failures += 1; }
    }
  }));
  return { items, scanned: values.length, verificationFailed: failures };
}

function parsePttArticle(html, title, url) {
  const $ = cheerio.load(html), content = $('#main-content').clone();
  if (!content.length) throw new Error('文章內容無法讀取');
  const currentTitle = $('.article-metaline').filter((_, node) => $(node).find('.article-meta-tag').text() === '標題').find('.article-meta-value').text();
  const seller = content.find('.article-metaline').filter((_, node) => $(node).find('.article-meta-tag').text() === '作者')
    .find('.article-meta-value').text().trim().split(/\s+/)[0];
  if (!/^\[賣(?:\/|\])/.test(plain(title)) || (currentTitle && (!/^\[賣(?:\/|\])/.test(plain(currentTitle)) || sold(currentTitle)))) return null;
  if (seller && content.find('.push').toArray().some(node => $(node).find('.push-userid').text().trim() === seller &&
      sold($(node).find('.push-content').text()))) return null;
  content.find('.push, .article-metaline, .article-metaline-right, .f2').remove();
  // Board template warnings mention sold prices, new goods and penalty numbers.
  // They are instructions, not the seller's product or transaction status.
  const body = content.text().normalize('NFKC').split(/\n--\s*\n/)[0]
    .replace(/\((?:禁止販售未拆封|沒有明確價格|購買日期、保固有無)[^\n)]*\)?/g, '');
  if (sold(`${title} ${body.replace(/換卡售出|升級售出/g, '')}`)) return null;
  const section = label => {
    const pattern = new RegExp(`(?:${label})[ \\t]*:[ \\t]*([\\s\\S]*?)(?=\\n[ \\t]*[◎○●]|$)`);
    return body.match(pattern)?.[1].trim() || '';
  };
  const priceText = section('欲售價格|售價|價格');
  if (!priceText || VARIABLE_PRICE.test(priceText) || /沒了|已無|已賣|已收訂|暫訂|暫定|(?:\d|元)\s*起/.test(priceText)) return null;
  const numbers = [...priceText.matchAll(/(?:\d{1,3}(?:,\d{3})+|\d{1,6})(?:\.\d+)?/g)]
    .map(match => Number(match[0].replace(/,/g, '')));
  if (numbers.length !== 1 || !Number.isSafeInteger(numbers[0]) || numbers[0] <= 0) return null;
  const condition = section('品樣狀況|商品狀況|使用狀況');
  return verified('ptt', title.replace(/^\[[^\]]+\]\s*/, ''), numbers[0], url, {
    evidence: `${title} ${condition}`,
    specificationText: `${section('硬體型號|商品名稱|產品名稱')} ${condition}`
  });
}
async function searchPttDirect(keyword, { timeoutMs = 25000, now = Date.now } = {}) {
  const signal = AbortSignal.timeout(timeoutMs);
  const posts = new Map();
  let url = `https://www.ptt.cc/bbs/HardwareSale/search?q=${encodeURIComponent(keyword)}`;
  for (let page = 0; page < 3 && url; page += 1) {
    const $ = cheerio.load(await get(url, 10000, signal));
    if (!$('.r-ent').length && !$('.btn-group-paging').length) throw new Error('PTT 公開搜尋頁無法讀取');
    $('.r-ent .title a').each((_, node) => {
      const title = plain($(node).text()), href = safeUrl('ptt', $(node).attr('href'));
      if (href && isRecentPttArticle(href, now()) && /^\[賣(?:\/|\])/.test(title) && matchesKeyword(title, keyword) && !sold(title)) posts.set(href, { title, url: href });
    });
    const next = $('.btn-group-paging a').filter((_, node) => $(node).text().includes('上頁')).attr('href');
    const nextUrl = next ? new URL(next, 'https://www.ptt.cc') : null;
    url = nextUrl?.hostname === 'www.ptt.cc' && nextUrl.pathname === '/bbs/HardwareSale/search' ? nextUrl.href : null;
    if (posts.size >= 30) break;
  }
  const result = await checkedMap([...posts.values()].slice(0, 30), async post => parsePttArticle(await get(post.url, 8000, signal), post.title, post.url), 3, signal);
  if (signal.aborted) result.failureMessage = 'PTT 文章核對逾時，未確認的刊登已略過，請稍後再試';
  return result;
}
async function searchViaGateway(source, keyword, directSearch) {
  const envPrefix = source.toUpperCase();
  const label = SOURCES[source];
  const base = process.env[`${envPrefix}_GATEWAY_URL`] ||
    (source !== 'mobile01' && process.env.RENDER === 'true' ? process.env.OLLAMA_BASE_URL : '');
  if (!base) return directSearch(keyword);
  const endpoint = new URL(base);
  if (endpoint.protocol !== 'https:' || endpoint.username || endpoint.password || endpoint.search || endpoint.hash) throw new Error(`${label} gateway 必須使用 HTTPS 網址`);
  const token = process.env[`${envPrefix}_GATEWAY_API_KEY`] || process.env.OLLAMA_API_KEY;
  if (!token) throw new Error(`${label} gateway 尚未設定驗證金鑰`);
  const headers = { Authorization: `Bearer ${token}` };
  if (process.env.OLLAMA_CF_ACCESS_CLIENT_ID && process.env.OLLAMA_CF_ACCESS_CLIENT_SECRET) {
    headers['CF-Access-Client-Id'] = process.env.OLLAMA_CF_ACCESS_CLIENT_ID;
    headers['CF-Access-Client-Secret'] = process.env.OLLAMA_CF_ACCESS_CLIENT_SECRET;
  }
  let response;
  try {
    response = await axios.post(base.replace(/\/+$/, '') + `/api/${source}/search`, { keyword }, { headers, timeout: source === 'carousell' ? 120000 : 60000, maxRedirects: 0, maxContentLength: 2 * 1024 * 1024 });
  } catch (error) {
    error.searchStage = 'gateway';
    throw error;
  }
  if (!Array.isArray(response.data?.items)) throw new Error(`${label} gateway 回傳格式不正確`);
  return response.data;
}

function parseYahoo(html) {
  const $ = cheerio.load(html);
  return $('a[href*="tw.bid.yahoo.com/item/"]').map((_, node) => {
    const anchor = $(node), url = safeUrl('yahoo-auction', anchor.attr('href'));
    const name = anchor.find('img[alt]').first().attr('alt') || anchor.find('[class*=sc-481yfv-7]').first().text();
    const text = plain(anchor.text());
    const price = fixedPrice(anchor.find('[class*=sc-1kltuah-2]').first().text());
    if (!url || !price || sold(text) || VARIABLE_PRICE.test(text)) return null;
    return listing('yahoo-auction', name, price, url, { evidence: text });
  }).get().filter(Boolean);
}
function parseYahooDetail(html, url) {
  const $ = cheerio.load(html);
  let item;
  try { item = JSON.parse($('#isoredux-data').text()).item; } catch (_) { throw new Error('Yahoo 商品資料無法驗證'); }
  if (!item || !Array.isArray(item.models)) throw new Error('Yahoo 商品狀態格式已變更');
  if (String(item.id) !== new URL(url).pathname.split('/')[2]) throw new Error('Yahoo 商品資料不一致');
  const stock = item.models.reduce((sum, model) => sum + (Number(model.qty) || 0), 0);
  const range = item.priceRange || {};
  if (Number(item.status) !== 2 || Number(item.type) !== 1 || stock <= 0 || item.isSnapshot || item.isBargain
    || item.hasMultiplePrice || (Number(range.lowPrice) > 0 && Number(range.lowPrice) !== Number(range.highPrice))
    || (Number(item.endTime) > 0 && Number(item.endTime) * 1000 <= Date.now()) || String(item.condition) !== '2') return null;
  return verified('yahoo-auction', item.title, Number(item.price), url, {
    evidence: `${item.title} ${textHtml(item.description)}`, specificationText: textHtml(item.description), usedCondition: true
  });
}
async function searchYahoo(keyword) {
  const $ = cheerio.load(await get(`https://tw.bid.yahoo.com/search/auction/product?p=${encodeURIComponent(keyword)}`, 15000));
  const links = [...new Set($('a[href*="tw.bid.yahoo.com/item/"]').map((_, node) => safeUrl('yahoo-auction', $(node).attr('href'))).get().filter(Boolean))];
  if (!links.length && /登入|驗證|captcha|Access Denied/i.test(textHtml($.html()))) throw new Error('Yahoo 公開搜尋頁暫時無法讀取');
  return checkedMap(links.slice(0, DETAIL_LIMIT), async url => parseYahooDetail(await get(url), url));
}

function parseCarousell(html) {
  const $ = cheerio.load(html);
  return $('a[href*="/p/"]').map((_, node) => {
    const anchor = $(node), url = safeUrl('carousell', anchor.attr('href'));
    const text = plain(anchor.text()), name = plain(anchor.find('img[alt]').first().attr('alt') || text.replace(/NT\$[\d,]+.*/, ''));
    const prices = [...text.matchAll(/NT\$\s*([\d,]+)/gi)];
    if (!url || prices.length !== 1) return null;
    return listing('carousell', name, Number(prices[0][1].replace(/,/g, '')), url, { evidence: text });
  }).get().filter(Boolean);
}
function productsJsonLd(html) {
  const $ = cheerio.load(html), products = [];
  function visit(value) {
    if (Array.isArray(value)) return value.forEach(visit);
    if (!value || typeof value !== 'object') return;
    if ([].concat(value['@type'] || []).includes('Product')) products.push(value);
    if (value['@graph']) visit(value['@graph']);
  }
  $('script[type="application/ld+json"]').each((_, node) => { try { visit(JSON.parse($(node).text())); } catch (_) { /* Invalid metadata is never used as a listing. */ } });
  return products;
}
function parseCarousellDetail(html, url) {
  const products = productsJsonLd(html);
  const product = products.find(value => [].concat(value.offers || []).some(offer => safeUrl('carousell', offer.url) === safeUrl('carousell', url)));
  if (!product) throw new Error('旋轉拍賣商品狀態無法驗證');
  const offers = [].concat(product.offers || []);
  if (offers.length !== 1) return null;
  const offer = offers[0];
  if (!/\/InStock$/.test(offer.availability || '') || !/\/(UsedCondition|RefurbishedCondition)$/.test(offer.itemCondition || '')
    || offer.priceCurrency !== 'TWD' || ('lowPrice' in offer) || ('highPrice' in offer)
    || (offer.priceValidUntil && new Date(`${offer.priceValidUntil}T23:59:59+08:00`).getTime() < Date.now())) return null;
  return verified('carousell', product.name, Number(offer.price), url, { evidence: product.description, specificationText: textHtml(product.description), usedCondition: true });
}
async function searchCarousellDirect(keyword) {
  const puppeteer = require('../scrapers/browser');
  const browser = await puppeteer.launch({ headless: true, pipe: true, timeout: 15000, args: ['--no-sandbox', '--disable-setuid-sandbox'] });
  try {
    const page = await browser.newPage();
    await page.goto(`https://tw.carousell.com/search/${encodeURIComponent(keyword)}/`, { waitUntil: 'domcontentloaded', timeout: 18000 });
    await page.waitForSelector('a[href*="/p/"]', { timeout: 6000 }).catch(() => {});
    const html = await page.content();
    if (/Just a moment|Attention Required|Checking your browser/.test(html)) throw new Error('旋轉拍賣公開搜尋遭到驗證阻擋');
    const $ = cheerio.load(html);
    const links = [...new Set($('a[href*="/p/"]').map((_, node) => safeUrl('carousell', $(node).attr('href'))).get().filter(Boolean))].slice(0, DETAIL_LIMIT);
    if (!links.length && /captcha|請登入/i.test(textHtml(html))) throw new Error('旋轉拍賣公開搜尋頁暫時無法讀取');
    await page.close();
    return await checkedMap(links, async url => {
      const detail = await browser.newPage();
      try {
        await detail.goto(url, { waitUntil: 'domcontentloaded', timeout: 12000 });
        await detail.waitForSelector('script[type="application/ld+json"]', { timeout: 3000 });
        return parseCarousellDetail(await detail.content(), url);
      } finally { await detail.close(); }
    }, 2);
  } finally { await browser.close(); }
}
async function searchCarousell(keyword) {
  return searchViaGateway('carousell', keyword, searchCarousellDirect);
}
function matchesMobile01(item, keyword) {
  const target = policy.intent(keyword);
  const listing = { ...item, name: withoutBaitModels(item.name) };
  return target.kind === 'model' ? policy.matchesModel(listing.name, target, true) : matchesComputerSearch(listing, keyword);
}
// The listing keeps the title without the appended model list, so the shared filters after this see the same title.
async function searchMobile01Direct(keyword) {
  const result = await searchMobile01Catalog(keyword, { matches: matchesMobile01, fixedPrice });
  return { ...result, items: result.items.map(item => {
    const name = withoutBaitModels(item.name);
    return verified('mobile01', name, item.price, item.url, { ...item, name });
  }) };
}
async function searchMobile01(keyword) {
  return searchViaGateway('mobile01', keyword, searchMobile01Direct);
}

const searchPtt = createDailyPttSearch(keyword => searchViaGateway('ptt', keyword, searchPttDirect), {
  file: process.env.PTT_MARKET_CACHE_PATH || path.join(__dirname, '../../.cache/ptt-market-search-v1.json'),
  errorMessage: error => sourceError(error, 'ptt')
});
const SEARCHERS = { ptt: searchPtt, carousell: searchCarousell, 'yahoo-auction': searchYahoo, mobile01: searchMobile01 };
function sourceError(error, source) {
  const status = error?.response?.status;
  if (error?.searchStage === 'gateway') {
    if (error.code === 'ENOTFOUND') return '通道網址無法解析，請更新 Render 的轉接服務網址';
    if (error.code === 'EAI_AGAIN') return '通道 DNS 暫時無法解析，請稍後再試';
    if (status === 401 || status === 403) return '轉接服務驗證失敗，請檢查金鑰與存取設定';
    if (status === 404) return '轉接服務不支援商品查詢，請確認網址並更新 gateway';
    if (status === 502 && /^本機無法讀取/.test(error.response?.data?.error || '')) return '轉接服務已連線，但無法讀取商品來源，請稍後再試';
    if ([502, 503, 504, 530].includes(status) || ['ECONNREFUSED', 'ECONNRESET'].includes(error.code)) return '轉接服務暫時無法使用，請確認本機 gateway 與通道正在運行';
    if (error.code === 'ECONNABORTED' || /timeout|timed out/i.test(error.message || '')) return '轉接服務連線逾時，請稍後再試';
    return status ? `轉接服務回應 HTTP ${status}` : '轉接服務連線失敗，請檢查通道與網路設定';
  }
  if (status === 403 || status === 429) return `來源拒絕讀取（HTTP ${status}），請稍後再試`;
  if (status) return `來源回應 HTTP ${status}`;
  if (error?.code === 'ECONNABORTED' || /timeout|timed out/i.test(error?.message || '')) return '來源連線逾時，請稍後再試';
  if (error?.code || /net::|Could not find Chrome|Failed to launch/i.test(error?.message || '')) return source === 'ptt' ? 'PTT 來源連線失敗，請稍後再試' : '來源連線或瀏覽器暫時無法使用';
  return error?.message || '來源無法讀取';
}
async function searchUsedProducts({ keyword, platforms = 'all', exclude = '', precise = false }, dependencies = {}) {
  const query = plain(keyword);
  if (!query || query.length > 80) throw new Error('請輸入 1 至 80 字的搜尋關鍵字');
  const requested = Array.isArray(platforms) ? platforms : String(platforms).split(',');
  const selected = Object.keys(SOURCES).filter(id => requested.includes('all') || requested.includes(id));
  if (!selected.length) throw new Error('請至少選擇一個二手查詢來源');
  const searchers = dependencies.searchers || SEARCHERS;
  const settled = await Promise.allSettled(selected.map(id => Promise.resolve().then(() => searchers[id](query))));
  const sourceStatus = {}, seen = new Set(), data = [];
  settled.forEach((result, index) => {
    const id = selected[index];
    if (result.status === 'rejected') {
      sourceStatus[id] = { name: SOURCES[id], status: 'unavailable', count: 0, message: sourceError(result.reason, id) };
      return;
    }
    const collection = Array.isArray(result.value) ? { items: result.value } : result.value;
    if (collection.refreshError) {
      sourceStatus[id] = { name: SOURCES[id], status: 'unavailable', count: 0, message: collection.refreshError, checkedAt: collection.checkedAt };
      return;
    }
    const items = collection.items || [];
    const verificationFailed = collection.verificationFailed || 0, discoveryFailed = collection.discoveryFailed || 0;
    const failures = verificationFailed + discoveryFailed;
    let count = 0;
    for (const item of items) {
      if (!item.verified || item.source !== id || (id === 'ptt' && !isRecentPttArticle(item.url)) ||
          !eligible(item, query, exclude, precise) || seen.has(item.url)) continue;
      seen.add(item.url); count += 1;
      data.push({ source: item.source, platform: item.platform, name: item.name, price: item.price, url: item.url,
        verifiedAt: item.verifiedAt || Date.now(), condition: 'used', specificationText: plain(item.specificationText).slice(0, 8000) });
    }
    const scanned = collection.scanned ?? items.length;
    sourceStatus[id] = { name: SOURCES[id], status: failures ? 'partial' : count ? 'ok' : 'empty', count,
      scanned, filtered: Math.max(0, scanned - count - verificationFailed), verificationFailed, discoveryFailed,
      ...(collection.checkedAt ? { checkedAt: collection.checkedAt } : {}),
      message: failures ? (collection.failureMessage || `${failures} 筆刊登或來源無法驗證，已略過`) : count ? '' : (collection.emptyMessage || '沒有符合二手、未標示售出及固定價格條件的商品') };
  });
  data.sort((left, right) => left.price - right.price);
  return { data, meta: { updatedAt: Date.now(), sourceStatus, mode: 'used' } };
}
module.exports = { SOURCES, eligible, fixedPrice, parsePttArticle, searchPttDirect, searchCarousellDirect, searchMobile01Direct,
  parseYahoo, parseYahooDetail, parseCarousell, parseCarousellDetail, searchUsedProducts };
