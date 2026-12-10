const fs = require('node:fs');
const path = require('node:path');
const axios = require('axios');
const cheerio = require('cheerio');
const { setTimeout: sleep } = require('node:timers/promises');
const { robotsPolicy } = require('../../scripts/used-sales/collect-ptt');
const { intent } = require('../../public/market-search-policy');

const ORIGIN = 'https://www.mobile01.com';
const COMPUTERS = '/marketcommoditylist.php?c=17';
const FORUM = { part_cpu: 296, part_gpu: 298, part_motherboard: 488, part_ram: 489 };
const USER_AGENT = 'NMDWSM-market-search/1.0 (public listing search; OpenAI Codex)';
const MAX_DETAILS = 6;
const CHALLENGE = /<title[^>]*>\s*(?:Just a moment|Access Denied|Attention Required)|challenge-platform|cf-challenge/i;
const normalize = value => String(value || '').normalize('NFKC').replace(/\s+/g, ' ').trim();
// Sellers append neighbouring models for search ('i5-12400 up to 4.4G 12700 13400 12600可參考'), which the list page may
// cut to '…可'. Matching and display use the title without that run, so a listing is judged by the model it sells.
const BAIT_MODELS = /(?:[A-Za-z]{0,3}\d{3,5}[A-Za-z]{0,3}[\s/、,，]*)+(?:可(?:參考)?|參考)(?=\s|$|[，,])/g;
// Without '可參考' only two endings are cut: models after the clock speed ('up to 5.2G 12900K 13900 12700') and models the
// listing is not ('非 GTX1630 GTX1650'). Other trailing numbers ('DDR4 16G 2666 3200', 'i5 12400 6800') stay.
const MODEL_TOKEN = String.raw`[A-Za-z]{0,3}\d{3,5}[A-Za-z]{0,4}`;
const MODELS_AFTER_CLOCK = new RegExp(String.raw`(up\s*to\s*\d(?:\.\d+)?\s*G(?:Hz)?)(?:[\s/、,，]*${MODEL_TOKEN})+\s*$`, 'i');
const MODELS_IT_IS_NOT = new RegExp(String.raw`\s*非(?:[\s/、,，]*${MODEL_TOKEN})+\s*$`);
const withoutBaitModels = value => normalize(normalize(normalize(value).replace(BAIT_MODELS, ' '))
  .replace(MODELS_AFTER_CLOCK, '$1').replace(MODELS_IT_IS_NOT, ''));

function mobile01Url(value) {
  try {
    const url = new URL(value, ORIGIN);
    const ids = url.searchParams.getAll('id');
    if (url.origin !== ORIGIN || url.username || url.password ||
        url.pathname !== '/marketcommodity.php' || ids.length !== 1 || !/^\d+$/.test(ids[0])) return null;
    return `${ORIGIN}/marketcommodity.php?id=${ids[0]}`;
  } catch { return null; }
}

// Rows of the category table only (商品名稱｜商品模式｜價格｜詢問數｜下架日期): the hot-item cards and side ads on the same
// page link to other categories. A row tagged 交換 may carry a placeholder price ('[交換] 三代i5桌機 168').
function mobile01ListRows(html) {
  const $ = cheerio.load(html);
  if (!$('title').text().includes('小惡魔市集') || !$('.l-listTable__tr').length) throw new Error('Mobile01 公開分類格式無法驗證');
  const rows = new Map();
  $('.l-listTable__tr').each((_, node) => {
    const cells = $(node).children('.l-listTable__td');
    const link = cells.first().find('a[href*="marketcommodity.php"]').first();
    const url = mobile01Url(link.attr('href'));
    const name = normalize(link.text());
    if (!url || !name || rows.has(url)) return;
    const priceText = normalize(cells.filter('.l-listTable__td--dollarRange').text());
    rows.set(url, {
      url, name, mode: normalize(cells.filter('[class*="author"]').text()),
      price: /^[\d,]+元$/.test(priceText) ? Number(priceText.replace(/[,元]/g, '')) : null,
      inquiries: Number(normalize(cells.filter('.l-listTable__td--quantity').text())) || 0,
      delistDate: normalize(cells.filter('.l-listTable__td--date').text()) || null,
      exchange: cells.first().find('.o-hashtag.is-exchange').length > 0
    });
  });
  return [...rows.values()];
}

function mobile01Links(html) {
  return mobile01ListRows(html).filter(row => !row.exchange && row.mode !== '競標').map(({ url, name }) => ({ url, name }));
}

function parseMobile01Detail(html, fixedPrice) {
  if (CHALLENGE.test(html)) throw new Error('Mobile01 商品頁出現驗證要求');
  const $ = cheerio.load(html);
  const title = normalize($('title').text()).replace(/\s*-\s*(?:小惡魔市集\s*-\s*)?Mobile01\s*$/, '');
  const field = label => $('td.c-detail__title').filter((_, node) => normalize($(node).text()) === `${label}:`)
    .first().next('td');
  const priceField = field('金額');
  const condition = normalize(field('商品狀況').text());
  const stock = normalize(field('數量').text()).match(/庫存\s*(\d+)\s*件/);
  const buy = $('#buy').filter((_, node) => !$(node).is('.is-disabled, [disabled], [aria-disabled=true]'));
  const price = fixedPrice(normalize(priceField.find('#direct_price').text()));
  const description = normalize($('.l-tab__container.is-active').first().text()).slice(0, 8000);
  const breadcrumbs = $('.c-breadCrumb a').map((_, node) => $(node).attr('href') || '').get();
  if (!breadcrumbs.some(href => /(?:^|\/)marketcommoditylist\.php\?c=17(?:&|$)/.test(href))) return null;
  if (!title || !/^(?:二手|中古)(?:品)?$/.test(condition) || !stock || Number(stock[1]) < 1 ||
      buy.length !== 1 || !price || /請選擇規格|價格區間/.test($('td.c-detail__info').text()) ||
      /\d+[\d,]*\s*(?:元)?\s*[-~～至]\s*\d+[\d,]*\s*元/.test(description)) return null;
  if (/已下架|已售出|商品已結束|已無庫存/.test(normalize($('.c-detail').text())) || /(?:可)?交換/.test(title)) return null;
  return { name: title, price, usedCondition: true, evidence: `${condition} ${description}`, specificationText: description };
}

// The daily index (scripts/mobile01-market-index.js) lists every part-forum listing; it only names candidates, and each
// one is still opened before it is shown. A part keyword reads its own forum in the index. A keyword with no part forum
// ('i5', 'i7電腦') reads the whole index and the computer category's first two pages, which the index does not cover.
// Without a fresh index the first two pages of the forum or category are read as before.
const INDEX_FILE = process.env.MOBILE01_INDEX_PATH || path.join(__dirname, '../../.cache/market/mobile01-index-v1.json');
const INDEX_FRESH_MS = 36 * 3600_000;
const DETAIL_CACHE_MS = 3600_000;
const COOLDOWN_MS = 30 * 60_000;
const sharedState = { details: new Map(), cooldownUntil: 0, index: null };

function readIndexFile(state = sharedState) {
  const { mtimeMs } = fs.statSync(INDEX_FILE);
  if (state.index?.mtimeMs !== mtimeMs) state.index = { mtimeMs, data: JSON.parse(fs.readFileSync(INDEX_FILE, 'utf8')) };
  return state.index.data;
}

function indexCandidates(keyword, matches, readIndex, now) {
  const category = intent(keyword).category;
  const part = FORUM[category] ? category.replace(/^part_/, '') : null;
  let index;
  try { index = readIndex(); } catch { return null; }
  if (index?.version !== 1) return null;
  const fresh = Object.entries(index.forums || {})
    .filter(([, forum]) => forum?.scannedAt && now - forum.scannedAt <= INDEX_FRESH_MS).map(([name]) => name);
  const forums = part ? fresh.filter(name => name === part) : fresh;
  if (!forums.length) return null;
  return { builtAt: index.builtAt, whole: !part,
    candidates: index.listings.filter(row => forums.includes(row.forum) && matches({ url: row.url, name: row.name }, keyword))
      .map(({ url, name }) => ({ url, name })) };
}

// Alternate the two sources so a broad keyword checks both computers and parts within the detail limit.
function interleave(first, second) {
  const merged = new Map();
  for (let i = 0; i < Math.max(first.length, second.length); i += 1) {
    for (const item of [first[i], second[i]]) if (item && !merged.has(item.url)) merged.set(item.url, item);
  }
  return [...merged.values()];
}

async function searchMobile01Catalog(keyword, { matches, fixedPrice, get = axios.get, wait = sleep, now = Date.now,
  readIndex = () => readIndexFile(), state = sharedState } = {}) {
  if (now() < state.cooldownUntil) throw new Error('Mobile01 剛限制過存取，暫停查詢 30 分鐘，請稍後再試');
  const signal = AbortSignal.timeout(36000);
  const options = { headers: { 'User-Agent': USER_AGENT }, maxRedirects: 0, timeout: 7000, signal, validateStatus: () => true };
  const robots = await get(ORIGIN + '/robots.txt', options);
  if (robots.status !== 200 || typeof robots.data !== 'string') throw new Error('Mobile01 robots.txt 無法確認');
  const policy = robotsPolicy(robots.data);
  const fetchPage = async (pathname, detail = false) => {
    if (!policy.allowed(pathname)) throw new Error('Mobile01 robots.txt 禁止讀取此路徑');
    const response = await get(ORIGIN + pathname, options);
    if ([401, 403, 429].includes(response.status) || response.headers?.['cf-mitigated'] === 'challenge' ||
        CHALLENGE.test(String(response.data)) || /login\.php|captcha/i.test(response.headers?.location || '')) {
      state.cooldownUntil = now() + COOLDOWN_MS;
      throw new Error(`Mobile01 公開頁面受到存取限制（HTTP ${response.status}）`);
    }
    if (detail && [301, 302, 303, 307, 308, 404, 410].includes(response.status)) return null;
    if (response.status !== 200) throw new Error(`Mobile01 回應 HTTP ${response.status}`);
    return response.data;
  };
  const fromIndex = indexCandidates(keyword, matches, readIndex, now());
  const pageMap = new Map();
  let discoveryFailed = 0, pageFailure;
  if (!fromIndex || fromIndex.whole) {
    const forum = FORUM[intent(keyword).category];
    const catalog = forum ? `/marketcommoditylist.php?f=${forum}` : COMPUTERS;
    try {
      for (const suffix of ['', '&p=2']) {
        await wait(policy.delay, undefined, { signal });
        for (const item of mobile01Links(await fetchPage(catalog + suffix))) {
          if (matches(item, keyword)) pageMap.set(item.url, item);
        }
        if (pageMap.size >= MAX_DETAILS) break;
      }
    } catch (error) {
      // With index candidates in hand, a computer-category page that fails only loses its own listings; an access
      // limit still stops the search.
      if (!fromIndex || /存取限制/.test(error.message || '')) throw error;
      discoveryFailed = 1;
      pageFailure = 'Mobile01 電腦分類頁讀取失敗，只列出每日索引中的商品';
    }
  }
  const candidates = (fromIndex?.whole ? interleave([...pageMap.values()], fromIndex.candidates)
    : fromIndex ? fromIndex.candidates : [...pageMap.values()]).slice(0, MAX_DETAILS);
  const items = [];
  let verificationFailed = 0, failureMessage = pageFailure;
  for (const [index, candidate] of candidates.entries()) {
    // A listing opened within the hour is not requested again; failed requests are never cached.
    const cached = state.details.get(candidate.url);
    if (cached && now() - cached.at < DETAIL_CACHE_MS) {
      if (cached.detail) items.push({ ...cached.detail, url: candidate.url });
      continue;
    }
    try {
      await wait(policy.delay, undefined, { signal });
      const url = new URL(candidate.url);
      const html = await fetchPage(url.pathname + url.search, true);
      const detail = (html && parseMobile01Detail(html, fixedPrice)) || null;
      state.details.set(candidate.url, { at: now(), detail });
      if (detail) items.push({ ...detail, url: candidate.url });
    } catch (error) {
      // Preserve results already verified, but stop requesting the source on a detail error.
      verificationFailed = candidates.length - index;
      failureMessage = error.message?.startsWith('Mobile01') ? error.message : 'Mobile01 商品頁連線失敗，未驗證的刊登已略過';
      break;
    }
  }
  return { items, scanned: candidates.length, verificationFailed, discoveryFailed, failureMessage,
    discovery: fromIndex?.whole ? 'index+pages' : fromIndex ? 'index' : 'pages',
    ...(fromIndex ? { indexBuiltAt: fromIndex.builtAt } : {}),
    emptyMessage: fromIndex?.whole ? '每日索引和電腦分類前兩頁都沒有符合條件的在架商品'
      : fromIndex ? '每日索引的在架商品中沒有符合條件的項目' : '公開電腦分類的前兩頁沒有找到符合條件的在架商品' };
}

module.exports = { ORIGIN, USER_AGENT, CHALLENGE, FORUM, withoutBaitModels, mobile01Url, mobile01ListRows, mobile01Links, parseMobile01Detail, searchMobile01Catalog };
