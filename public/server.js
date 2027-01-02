// 1. 載入 dotenv 並支援 .env / key.env 兩種環境檔
const dotenv = require('dotenv');
const http = require('http');
const fs = require('fs');
const path = require('path');

const rootDir = path.resolve(__dirname, '..');
const envCandidates = [
    path.join(rootDir, '.env'),
    path.join(rootDir, 'key.env')
];

for (const envFile of envCandidates) {
    if (fs.existsSync(envFile)) {
        dotenv.config({ path: envFile });
    }
}

// SQLite 資料庫
const db = require('./db.js');
const { isBodyTooLarge, parseJsonBody } = require('./json-body');
const { searchProductsWithMeta, searchProducts, marketChartFlags } = require('../src/services/search');
const { rutenCondition } = require('../src/services/computer-product');
const { HOMEPAGE_DISCOUNT_EXCLUSIONS } = require('../src/data/homepage-discount-exclusions');
const { judgeListing } = require('../src/services/used-price-archive');
const { loadUsedPriceReferences } = require('../src/services/used-price-references');
const { getRecommendationsWithMeta, getRecommendations } = require('../src/services/recommendation');
const { DAY_MS: EXCHANGE_RATE_DAY_MS, getUsdNtdRate } = require('../src/services/exchange-rate');
const {
    TEST_WARNING, UNSUPPORTED_MODEL_MESSAGE, calculateValuation, calculateNvidiaGpuValuation,
    getNvidiaGpuPricingProfile, isNvidiaGpuModel, isLegacyIntelCoreCpuModel
} = require('../src/services/valuation');
const { estimateFromMarket, validMarketDeals } = require('../src/services/valuation-pipeline');
const { extractHardwareTaxonomy } = require('../src/services/hardware-taxonomy');

const PORT = process.env.PORT || 3000;
const PUBLIC_DIR = path.resolve(__dirname);
const SCRAPE_RATE_LIMIT = 5;
const SCRAPE_RATE_WINDOW_MS = 60 * 1000;
const scrapeRequestsByIp = new Map();
const BLOCKED_STATIC_EXTENSIONS = new Set(['.db', '.sqlite', '.sqlite3']);
const BLOCKED_STATIC_FILES = new Set(['users.json', 'products.json', 'posts.json']);
const LEGACY_PAGE_ROUTES = new Set([
    '/login', '/login.html', '/account', '/account.html',
    '/forum', '/forum.html',
    '/marketplace', '/marketplace.html', '/seller', '/seller.html',
    '/products', '/products.html', '/product', '/product.html',
    '/cart', '/cart.html', '/checkout', '/checkout.html',
    '/transactions', '/transactions.html'
]);
const LEGACY_API_PREFIXES = [
    '/api/login', '/api/register', '/api/account', '/api/posts',
    '/api/products', '/api/favorites', '/api/cart', '/api/transactions'
];

function isLegacyApiPath(pathname) {
    return LEGACY_API_PREFIXES.some(prefix => pathname === prefix || pathname.startsWith(prefix + '/'));
}
function fetchTextWithTimeout(targetUrl, headers = {}, timeoutMs = 8000) {
    return new Promise((resolve, reject) => {
        const mod = targetUrl.startsWith('https:') ? require('https') : require('http');
        const req = mod.get(targetUrl, { headers }, (res) => {
            if (res.statusCode >= 300 && res.statusCode < 400 && res.headers.location) {
                const nextUrl = new URL(res.headers.location, targetUrl).href;
                res.resume();
                return fetchTextWithTimeout(nextUrl, headers, timeoutMs).then(resolve, reject);
            }
            if (res.statusCode < 200 || res.statusCode >= 300) {
                res.resume();
                return reject(new Error(`HTTP ${res.statusCode}`));
            }
            let raw = '';
            res.setEncoding('utf8');
            res.on('data', chunk => { raw += chunk; });
            res.on('end', () => resolve(raw));
        });
        req.on('error', reject);
        req.setTimeout(timeoutMs, () => {
            req.destroy(new Error('Request timeout'));
        });
    });
}

const NON_COMPONENT_TITLE_REGEX = /筆電|筆記型電腦|laptop|notebook|套裝|主機|整機|桌機|準系統|desktop|pc\b|workstation|空機殼|機殼|水冷|散熱器|風扇支架|顯卡支架|支架|延長線|轉接線|電源線|排線|保護貼|貼膜|貼紙|防塵塞|外接盒|模型|鑰匙圈|抱枕|公仔|玩具|盲盒|空盒|彩盒|外盒|故障|零件機|報廢|僅供參考|補差價|一元起標|1元起標/i;

const VARIANT_GUARD_RULES = [
    { match: /\brtx\s*4060\b/i, forbid: /\b4060\s*ti\b|\bsuper\b/i },
    { match: /\brtx\s*4070\b/i, forbid: /\b4070\s*(?:ti|super)\b/i },
    { match: /\brtx\s*5070\b/i, forbid: /\b5070\s*(?:ti|super)\b/i },
    { match: /\brtx\s*3080\b/i, forbid: /\b3080\s*ti\b/i },
    { match: /\brx\s*9070\s*xt\b/i, forbid: null },
    { match: /\bi5-13600k\b/i, forbid: /13600kf|13600t|13600h/i },
    { match: /\bryzen\s*7\s*7800x3d\b/i, forbid: /7800x\b(?!3d)|7800h/i }
];

function isRelevantHardwareListing(title, keyword, priceNtd, minPrice = 0, maxPrice = Infinity) {
    const cleanTitle = String(title || '').trim();
    if (!cleanTitle) return false;
    if (!Number.isFinite(priceNtd) || priceNtd < minPrice || priceNtd > maxPrice) return false;
    if (NON_COMPONENT_TITLE_REGEX.test(cleanTitle)) return false;

    const normalizedTitle = cleanTitle.toLowerCase().replace(/[-_\s]/g, '');
    const coreTokens = String(keyword || '')
        .toLowerCase()
        .replace(/[-_]/g, ' ')
        .split(/\s+/)
        .filter(tok => /\d/.test(tok)); // 只要求含數字的核心型號（如 4060、7800x3d、13600k、32gb）
    if (coreTokens.length > 0 && !coreTokens.every(tok => normalizedTitle.includes(tok))) {
        return false;
    }

    for (const rule of VARIANT_GUARD_RULES) {
        if (rule.match.test(keyword) && rule.forbid && rule.forbid.test(cleanTitle)) {
            return false;
        }
    }
    return true;
}

function extractRealisticSoldPrice(title, minPrice = 1000, maxPrice = 150000) {
    // 優先抓取明確標註貨幣符號或「售/價格」後的數字，避免誤抓型號（如 4060、3080、13600）
    const explicitMatches = [
        ...title.matchAll(/(?:NT\$|NTD|\$|售價|價格|已售|售出)\s*[:：]?\s*([\d,]{3,7})/gi)
    ];
    for (const m of explicitMatches) {
        const val = Number(m[1].replace(/,/g, ''));
        if (Number.isFinite(val) && val >= minPrice && val <= maxPrice) {
            return val;
        }
    }
    return null;
}

// The used price history keeps only what the archive rules accept (src/services/used-price-archive.js): one item at
// one explicit NT$ price, used by evidence in the item itself, of the searched model, its price judged only by
// earlier sales of the same SKU. Listings found again refresh their record instead of adding rows.
function archiveUsedListings(items, keyword, category) {
    const { references, skuOf } = loadUsedPriceReferences();
    const observedAt = new Date().toISOString();
    const judged = (Array.isArray(items) ? items : [])
        .map(item => judgeListing(item, keyword, { references, observedAt, skuOf }));
    return db.recordUsedPriceObservations(judged, observedAt, { category });
}

async function fetchSoldListingsSupplement(keyword, requestedPlatforms = [], priceBounds = {}) {
const USED_CRAWL_INTERVAL_MS = 3 * 24 * 60 * 60 * 1000; // 每三天執行一次
const USED_LOOKBACK_DAYS = 180; // 放寬回溯時間至半年（180 天）
const PTT_MAX_PAGES_PER_KEYWORD = 15; // PTT 單一關鍵字最多翻 6 頁（避免過度請求）

function parsePttPostTimeMs(url) {
    const match = String(url || '').match(/\/M\.(\d{10})\./);
    return match ? Number(match[1]) * 1000 : null;
}

function normalizeListingDedupKey(item) {
    const rawUrl = String(item?.url || '').trim();
    if (rawUrl) {
        try {
            const parsed = new URL(rawUrl);
            parsed.hash = '';
            return `url:${parsed.origin}${parsed.pathname}`.toLowerCase();
        } catch (_) {
            return `url:${rawUrl.split('#')[0].split('?')[0]}`.toLowerCase();
        }
    }
    const platform = String(item?.platform || '').trim().toLowerCase();
    const name = String(item?.name || item?.productName || '').trim().toLowerCase();
    const price = String(item?.priceNtd ?? item?.price ?? '').replace(/[^\d]/g, '');
    return `fallback:${platform}|${name}|${price}`;
}

function dedupeListings(items, seenKeys = new Set()) {
    const output = [];
    for (const item of Array.isArray(items) ? items : []) {
        if (!item) continue;
        const key = normalizeListingDedupKey(item);
        if (seenKeys.has(key)) continue;
        seenKeys.add(key);
        output.push(item);
    }
    return output;
}

async function fetchSoldListingsSupplement(keyword, requestedPlatforms = [], priceBounds = {}) {
const wantPcdvd = wantAll || requestedPlatforms.includes('pcdvd');
    const wantOcbid = wantAll || requestedPlatforms.includes('ocbid');
    const wantCoolaler = wantAll || requestedPlatforms.includes('coolaler');
    const wantMobile01 = wantAll || requestedPlatforms.includes('mobile01_sold');
    if (!wantPtt && !wantEbay && !wantCoolaler && !wantPcdvd && !wantOcbid && !wantMobile01) return [];
if (wantPtt) {
        try {
            const pttQuery = String(priceBounds.pttQuery || q).trim();
            let nextUrl = `https://www.ptt.cc/bbs/HardwareSale/search?q=${encodeURIComponent(pttQuery)}`;
            let reachedCutoff = false;
            const pttHeaders = { ...baseHeaders, Cookie: 'over18=1' };

            for (let page = 1; page <= maxPages && nextUrl && !reachedCutoff; page++) {
                const html = await fetchTextWithTimeout(nextUrl, pttHeaders, 8000);
                const entryRegex = /<div class="r-ent">([\s\S]*?)<\/div>\s*<\/div>/g;
                let match;
                while ((match = entryRegex.exec(html)) !== null) {
                    const block = match[1];
                    const linkMatch = block.match(/<a href="([^"]+)">([^<]+)<\/a>/);
                    if (!linkMatch) continue;
                    const href = linkMatch[1];
                    const fullUrl = `https://www.ptt.cc${href}`;
                    const postTimeMs = parsePttPostTimeMs(fullUrl);
                    if (postTimeMs && postTimeMs < cutoffMs) {
                        reachedCutoff = true;
                        continue;
                    }
                    const title = linkMatch[2].trim();
                    // 放寬：只要是 [賣/ 開頭就收（不再要求標題一定要有「已售/售出」）
                    if (!/^\[賣\//.test(title)) continue;
                    if (NON_COMPONENT_TITLE_REGEX.test(title)) continue;

                    const isSold = /已售|售出|已成交/.test(title);
                    let price = extractRealisticSoldPrice(title, minPrice, maxPrice);

                    // 標題沒有價格時，進入內文抓「欲售價格」
                    if (!price) {
                        try {
                            const postHtml = await fetchTextWithTimeout(fullUrl, pttHeaders, 6000);
                            const bodyMatch = postHtml.match(/(?:欲售價格|售價|價格|出售價)\s*[:：]?\s*(?:NT\$?|NTD|\$)?\s*([\d,]{3,7})/i);
                            if (bodyMatch) {
                                const val = Number(bodyMatch[1].replace(/,/g, ''));
                                if (Number.isFinite(val) && val >= minPrice && val <= maxPrice) {
                                    price = val;
                                }
                            }
                            await new Promise(r => setTimeout(r, 250)); // 禮貌間隔避免被限流
                        } catch (_) {}
                    }

                    if (!price || !isRelevantHardwareListing(title, pttQuery, price, minPrice, maxPrice)) continue;
                    const item = {
                        platform: isSold ? 'PTT 硬體版 (已成交)' : 'PTT 硬體版',
                        name: title,
                        price: `NT$ ${price.toLocaleString('en-US')}`,
                        currency: 'TWD',
                        condition: 'used',
                        isSold,
                        url: fullUrl,
                        postedAt: postTimeMs ? new Date(postTimeMs).toISOString() : undefined
                    };
                    const key = normalizeListingDedupKey(item);
                    if (!seenKeys.has(key)) {
                        seenKeys.add(key);
                        results.push(item);
                    }
                }
                const prevMatch = html.match(/<a class="btn wide" href="([^"]+)">[^<]*上頁/);
                nextUrl = prevMatch ? `https://www.ptt.cc${prevMatch[1].replace(/&amp;/g, '&')}` : null;
                if (nextUrl && !reachedCutoff) {
                    await new Promise(r => setTimeout(r, 600));
                }
            }
        } catch (err) {
            console.warn(`[PTT 補抓] ${q} 略過: ${err.message}`);
        }
    }
    if (wantEbay) {
        try {
            const rateInfo = await getUsdNtdRate().catch(() => null);
            const usdRate = Number(rateInfo?.rate) || 32.0;
            const ebayUrl = `https://www.ebay.com/sch/i.html?_nkw=${encodeURIComponent(q)}&LH_Sold=1&LH_Complete=1&LH_ItemCondition=3000`;
            const html = await fetchTextWithTimeout(ebayUrl, baseHeaders, 8000);
            const itemBlocks = html.split('class="s-item ').slice(1, 15);
            for (const block of itemBlocks) {
                const titleMatch = block.match(/s-item__title[^>]*>(?:<span[^>]*>)?([^<]+)/i);
                const priceMatch = block.match(/s-item__price[^>]*>\s*(?:US\s*)?\$([\d,]+(?:\.\d+)?)/i);
                const hrefMatch = block.match(/s-item__link[^>]*href="([^"]+)"/i);
                if (!titleMatch || !priceMatch) continue;
                const title = titleMatch[1].replace(/^New Listing/i, '').trim();
                if (!title || /Shop on eBay/i.test(title)) continue;
                const usdVal = Number(priceMatch[1].replace(/,/g, ''));
                if (!Number.isFinite(usdVal) || usdVal <= 15) continue;
                const priceNtd = Math.round(usdVal * usdRate);
                if (!isRelevantHardwareListing(title, q, priceNtd, minPrice, maxPrice)) continue;
                results.push({
                    platform: 'eBay (已成交)',
                    name: title,
                    price: `$${usdVal.toFixed(2)}`,
                    originalPrice: `$${usdVal.toFixed(2)}`,
                    currency: 'USD',
                    priceNtd,
                    exchangeRate: usdRate,
                    exchangeRateSource: rateInfo?.source || '參考匯率',
                    exchangeRateQuoteDate: rateInfo?.quoteDate || '',
                    condition: 'used',
                    isSold: true,
                    url: hrefMatch ? hrefMatch[1].split('?')[0] : ''
                });
            }
        } catch (_) {}
    }

    // 滄者極限：只抓含「成交 / 已售」的文章
    if (wantCoolaler) {
        try {
            const coolalerQuery = `${q} 成交`;
            const coolalerUrl = `https://www.coolaler.com/forums/search/1/?q=${encodeURIComponent(coolalerQuery)}&o=date`;
            const html = await fetchTextWithTimeout(coolalerUrl, baseHeaders, 8000);
            const topicRegex = /contentRow-title[\s\S]*?<a href="([^"]+)"[^>]*>([\s\S]*?)<\/a>/g;
            let match;
            let count = 0;
            while ((match = topicRegex.exec(html)) !== null && count < 20) {
                count++;
                const href = match[1];
                const fullUrl = href.startsWith('http') ? href : `https://www.coolaler.com${href}`;
                const title = match[2].replace(/<[^>]+>/g, '').trim();
                if (!title || !/已售出|已成交|成交|售出/.test(title)) continue;
                const price = extractRealisticSoldPrice(title, minPrice, maxPrice);
                if (!price || !isRelevantHardwareListing(title, q, price, minPrice, maxPrice)) continue;
                const item = {
                    platform: '滄者極限 (已成交)',
                    name: title,
                    price: `NT$ ${price.toLocaleString('en-US')}`,
                    currency: 'TWD',
                    condition: 'used',
                    isSold: true,
                    url: fullUrl
                };
                const key = normalizeListingDedupKey(item);
                if (!seenKeys.has(key)) {
                    seenKeys.add(key);
                    results.push(item);
                }
            }
        } catch (err) {
            console.warn(`[Coolaler 成交] ${q} 略過: ${err.message}`);
        }
    }

    // PCDVD 二手硬體區（forumdisplay.php?f=35）：只抓已售／成交
    if (wantPcdvd) {
        try {
            const maxPcdvdPages = 3;
            for (let page = 1; page <= maxPcdvdPages; page++) {
                const pcdvdUrl = `https://www.pcdvd.com.tw/forumdisplay.php?f=35&page=${page}`;
                const html = await fetchTextWithTimeout(pcdvdUrl, baseHeaders, 8000);
                const threadRegex = /<a[^>]+href="(showthread\.php\?[^"]*t=\d+[^"]*)"[^>]*>([\s\S]*?)<\/a>/gi;
                let match;
                while ((match = threadRegex.exec(html)) !== null) {
                    const relUrl = match[1].replace(/&amp;/g, '&');
                    const fullUrl = `https://www.pcdvd.com.tw/${relUrl}`;
                    const title = match[2].replace(/<[^>]+>/g, '').trim();
                    if (!title || !/已售出|已成交|已售|售出|成交/.test(title)) continue;
                    const price = extractRealisticSoldPrice(title, minPrice, maxPrice);
                    if (!price || !isRelevantHardwareListing(title, q, price, minPrice, maxPrice)) continue;
                    const item = {
                        platform: 'PCDVD (已成交)',
                        name: title,
                        price: `NT$ ${price.toLocaleString('en-US')}`,
                        currency: 'TWD',
                        condition: 'used',
                        isSold: true,
                        url: fullUrl
                    };
                    const key = normalizeListingDedupKey(item);
                    if (!seenKeys.has(key)) {
                        seenKeys.add(key);
                        results.push(item);
                    }
                }
                await new Promise(r => setTimeout(r, 800));
            }
        } catch (err) {
            console.warn(`[PCDVD 成交] ${q} 略過: ${err.message}`);
        }
    }

    // ocbid.tw：依關鍵字查詢，僅保留標記為已售／已結標／成交的紀錄
    if (wantOcbid) {
        try {
            const ocbidUrl = `https://ocbid.tw/?s=${encodeURIComponent(q)}`;
            const html = await fetchTextWithTimeout(ocbidUrl, baseHeaders, 8000);
            const linkRegex = /<a[^>]+href="(https?:\/\/ocbid\.tw\/[^"]+)"[^>]*>([\s\S]*?)<\/a>/gi;
            let match;
            let count = 0;
            while ((match = linkRegex.exec(html)) !== null && count < 40) {
                const fullUrl = match[1].split('#')[0];
                const title = match[2].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
                if (!title || title.length < 5) continue;
                if (!/已售出|已成交|已售|售出|已結標|結標|成交/.test(title)) continue;
                const price = extractRealisticSoldPrice(title, minPrice, maxPrice);
                if (!price || !isRelevantHardwareListing(title, q, price, minPrice, maxPrice)) continue;
                count++;
                const item = {
                    platform: 'OCBid (已成交)',
                    name: title,
                    price: `NT$ ${price.toLocaleString('en-US')}`,
                    currency: 'TWD',
                    condition: 'used',
                    isSold: true,
                    url: fullUrl
                };
                const key = normalizeListingDedupKey(item);
                if (!seenKeys.has(key)) {
                    seenKeys.add(key);
                    results.push(item);
                }
            }
        } catch (err) {
            console.warn(`[OCBid 成交] ${q} 略過: ${err.message}`);
        }
    }
// Mobile01 市集（篩選電腦硬體關鍵字，只抓已售／成交）
    if (wantMobile01) {
        try {
            const pcCategoryRegex = /電腦|硬體|顯卡|顯示卡|CPU|處理器|主機板|記憶體|RAM|DDR4|DDR5|RTX|GTX|RX\s*\d|Ryzen|Core\s*i|Intel|AMD/i;
            const maxPages = 3;
            for (let page = 1; page <= maxPages; page++) {
                // 若要鎖定特定分類編號，可自行在網址後加上 &c=分類編號
                const m01Url = `https://www.mobile01.com/marketlist.php?q=${encodeURIComponent(q)}&p=${page}`;
                const html = await fetchTextWithTimeout(m01Url, baseHeaders, 8000);
                const itemRegex = /<a[^>]+href="(\/?marketcommodity\.php\?id=\d+[^"]*)"[^>]*>([\s\S]*?)<\/a>/gi;
                let match;
                while ((match = itemRegex.exec(html)) !== null) {
                    const relUrl = match[1].replace(/&amp;/g, '&').replace(/^\//, '');
                    const fullUrl = `https://www.mobile01.com/${relUrl}`;
                    const title = match[2].replace(/<[^>]+>/g, '').replace(/\s+/g, ' ').trim();
                    if (!title || !pcCategoryRegex.test(title)) continue;
                    if (!/已售出|已成交|已售|售出|成交|已關閉/.test(title)) continue;
                    const price = extractRealisticSoldPrice(title, minPrice, maxPrice);
                    if (!price || !isRelevantHardwareListing(title, q, price, minPrice, maxPrice)) continue;
                    const item = {
                        platform: 'Mobile01 市集 (已成交)',
                        name: title,
                        price: `NT$ ${price.toLocaleString('en-US')}`,
                        currency: 'TWD',
                        condition: 'used',
                        isSold: true,
                        url: fullUrl
                    };
                    const key = normalizeListingDedupKey(item);
                    if (!seenKeys.has(key)) {
                        seenKeys.add(key);
                        results.push(item);
                    }
                }
                await new Promise(r => setTimeout(r, 800));
            }
        } catch (err) {
            console.warn(`[Mobile01 成交] ${q} 略過: ${err.message}`);
        }
    }
const WATCHED_USED_TARGETS = [
    { keyword: 'RTX 4060', pttQuery: '4060', category: 'gpu', minPrice: 5500, maxPrice: 13500, exclude: 'Ti SUPER 筆電 套裝 主機 空盒 支架 延長線 故障' },
    { keyword: 'RTX 4070', pttQuery: '4070', category: 'gpu', minPrice: 10000, maxPrice: 22000, exclude: 'Ti SUPER 筆電 套裝 主機 空盒 支架 延長線 故障' },
    { keyword: 'RTX 5070', pttQuery: '5070', category: 'gpu', minPrice: 14000, maxPrice: 28000, exclude: 'Ti SUPER 筆電 套裝 主機 空盒 支架 延長線 故障' },
    { keyword: 'RTX 3080', pttQuery: '3080', category: 'gpu', minPrice: 7000, maxPrice: 17000, exclude: 'Ti 筆電 套裝 主機 空盒 支架 延長線 故障' },
    { keyword: 'RX 9070 XT', pttQuery: '9070', category: 'gpu', minPrice: 15000, maxPrice: 30000, exclude: '筆電 套裝 主機 空盒 支架 延長線 故障' },
    { keyword: 'i5-13600K', pttQuery: '13600K', category: 'cpu', minPrice: 4000, maxPrice: 10500, exclude: '13600KF 套裝 主機 主機板 散熱器 風扇 空盒 故障' },
    { keyword: 'Ryzen 7 7800X3D', pttQuery: '7800X3D', category: 'cpu', minPrice: 8000, maxPrice: 16500, exclude: '套裝 主機 主機板 散熱器 風扇 空盒 故障' },
    { keyword: 'DDR5 32GB', pttQuery: 'DDR5', category: 'ram', minPrice: 1800, maxPrice: 6500, exclude: '筆電 SO-DIMM SODIMM ECC 伺服器 套裝 主機 散熱片 故障' }
];
let isScheduledCrawlRunning = false;
async function runUsedPriceBackgroundCrawl() {
    if (isScheduledCrawlRunning) return;
    isScheduledCrawlRunning = true;
    try {
        await databaseReady;
        const runSeenKeys = new Set();
        for (const target of WATCHED_USED_TARGETS) {
            try {
                const priceBounds = {
                    minPrice: target.minPrice,
                    maxPrice: target.maxPrice,
                    pttQuery: target.pttQuery || target.keyword,
                    maxAgeDays: USED_LOOKBACK_DAYS,
                    maxPages: PTT_MAX_PAGES_PER_KEYWORD
                };
                // 優先使用專案原本的爬蟲抓取 PTT，搭配其他二手平台，並放寬至半年（180 天）
                const searchOut = await searchProductsWithMeta({
                    keyword: target.keyword,
                    platforms: 'ptt,mobile01,ruten,yahoo-auction,carousell',
                    condition: 'used',
                    precise: true,
                    exclude: target.exclude,
                    maxAgeDays: USED_LOOKBACK_DAYS
                });
                const baseItems = Array.isArray(searchOut?.data)
                    ? searchOut.data
                    : (Array.isArray(searchOut?.items) ? searchOut.items : []);

                // PTT 補抓半年內多頁已成交文章
                const pttSoldSupplement = await fetchSoldListingsSupplement(
                    target.keyword,
                    ['ptt'],
                    priceBounds
                );
               const otherSoldItems = await fetchSoldListingsSupplement(
                    target.keyword,
                    ['ebay_sold', 'coolaler', 'pcdvd', 'ocbid', 'mobile01_sold'],
                    priceBounds
                );
                // 跨來源去重後再歸檔
                const dedupedItems = dedupeListings(
                    [...baseItems, ...pttSoldSupplement, ...otherSoldItems],
                    runSeenKeys
                );
                const pttRows = dedupedItems
                .filter(it => /ptt/i.test(String(it.platform || '')) || /ptt\.cc/i.test(String(it.url || '')))
                .map(it => ({
                    keyword: target.keyword,
                    category: target.category,
                    platform: it.platform || 'PTT 硬體版',
                    name: it.name || it.productName || '',
                    price: it.price,
                    priceNtd: it.priceNtd,
                    isSold: Boolean(it.isSold || /已售|售出|已成交/.test(String(it.name || it.platform || ''))),
                    postedAt: it.postedAt || null,
                    url: it.url || ''
                }));
            const otherRows = dedupedItems
                .filter(it => !(/ptt/i.test(String(it.platform || '')) || /ptt\.cc/i.test(String(it.url || ''))));

            if (pttRows.length > 0) {
                await db.savePttPriceHistoryBatch(pttRows);
            }
            if (otherRows.length > 0) {
                await archiveUsedListings(otherRows, target.keyword, target.category);
            }
                console.log(
                    `[定時爬蟲] ${target.keyword}: 原生 ${baseItems.length} 筆 + PTT 半年補抓 ${pttSoldSupplement.length} 筆 + 其他 ${otherSoldItems.length} 筆 -> 去重後送交歸檔 ${dedupedItems.length} 筆`
                );
            } catch (itemErr) {
                console.warn(`[定時爬蟲] ${target.keyword} 略過: ${itemErr.message}`);
            }
            await new Promise(r => setTimeout(r, 4000));
        }
    } catch (err) {
        console.error('[定時爬蟲] 執行失敗:', err.message);
    } finally {
        isScheduledCrawlRunning = false;
    }
}
// --- SQLite 資料庫初始化 ---
const databaseReady = db.initDatabase().then(() => {
    console.log('✅ 資料庫已連接');
}).catch(err => {
    console.error('❌ 資料庫連接失敗:', err.message);
    process.exit(1);
});

function sendJson(res, statusCode, data) {
    res.writeHead(statusCode, { 'Content-Type': 'application/json; charset=utf-8' });
    res.end(JSON.stringify(data));
}

function isBlockedStaticFile(filePath) {
    const fileName = path.basename(filePath).toLowerCase();
    const ext = path.extname(fileName);
    return BLOCKED_STATIC_EXTENSIONS.has(ext) || BLOCKED_STATIC_FILES.has(fileName);
}

function getClientIp(req) {
    const forwardedFor = req.headers['x-forwarded-for'];
    if (forwardedFor) return String(forwardedFor).split(',')[0].trim();
    return req.socket.remoteAddress || 'unknown';
}

function checkScrapeRateLimit(req) {
    const now = Date.now();
    const ip = getClientIp(req);
    const recentRequests = (scrapeRequestsByIp.get(ip) || [])
        .filter(timestamp => now - timestamp < SCRAPE_RATE_WINDOW_MS);

    if (recentRequests.length >= SCRAPE_RATE_LIMIT) {
        scrapeRequestsByIp.set(ip, recentRequests);
        const retryAfterSeconds = Math.ceil(
            (SCRAPE_RATE_WINDOW_MS - (now - recentRequests[0])) / 1000
        );
        return { allowed: false, retryAfterSeconds };
    }

    recentRequests.push(now);
    scrapeRequestsByIp.set(ip, recentRequests);

    // 清理已過期的 IP 記錄，避免長期累積。
    if (scrapeRequestsByIp.size > 1000) {
        for (const [storedIp, timestamps] of scrapeRequestsByIp) {
            if (!timestamps.some(timestamp => now - timestamp < SCRAPE_RATE_WINDOW_MS)) {
                scrapeRequestsByIp.delete(storedIp);
            }
        }
    }

    return { allowed: true };
}

// --- 輔助函式 ---
function setCorsHeaders(res) {
    res.setHeader('Access-Control-Allow-Origin', '*');
    res.setHeader('Access-Control-Allow-Methods', 'GET,POST,OPTIONS');
    res.setHeader('Access-Control-Allow-Headers', 'Content-Type');
}

// --- 建立伺服器與 API 路由 ---
const server = http.createServer(async(req, res) => {
    // 使用新的 URL API 來替換掉被棄用的 url.parse
    const baseURL = `http://${req.headers.host}`;
    const parsedUrl = new URL(req.url, baseURL);
    const pathname = parsedUrl.pathname;
    if (require('../src/services/cpu-library').handleCpuReferenceRequest(req, res, parsedUrl)) return;

    // 處理 CORS 預檢請求
    if (req.method === 'OPTIONS') {
        setCorsHeaders(res);
        res.writeHead(204);
        res.end();
        return;
    }
    await databaseReady;
    // ========================================================
    // 理瓦數計算與驅動程式 API
    // ========================================================
    setCorsHeaders(res);

    if (req.method === 'GET') {
        const sqlite3 = require('sqlite3').verbose();
        const database = new sqlite3.Database(path.join(__dirname, 'nmdwsm.db'));

        // 1. GPU 瓦數資料 API
        if (pathname === '/api/gpu-data') {
            database.all('SELECT * FROM "GPU_Power_Supply_Data_2010_TO_2026"', [], (err, rows) => {
                if (err) sendJson(res, 500, { error: err.message });
                else sendJson(res, 200, rows);
                database.close();
            });
            return;
        }

        // 2. CPU 瓦數資料 API (配合您新增的 CPU 表格)
        if (pathname === '/api/cpu-data') {
            database.all('SELECT * FROM "CPU_Power_Supply_Data_2010_TO_2026"', [], (err, rows) => {
                if (err) sendJson(res, 500, { error: err.message });
                else sendJson(res, 200, require('../src/data/cpu-power-supplements').supplementCpuPower(rows));
                database.close();
            });
            return;
        }

        // 3. 驅動程式連結 API (注意表名的雙引號)
        if (pathname === '/api/driver-links') {
            database.all('SELECT * FROM "GPU_Driver_Links-ExactFormat"', [], (err, rows) => {
                if (err) sendJson(res, 500, { error: err.message });
                else sendJson(res, 200, rows);
                database.close();
            });
            return;
        }
        // 4. 首頁視覺化圖表資料 API
        if (pathname === '/api/charts/hardware-prices' || pathname === '/api/charts/overview') {
            const queryAll = (sql) => new Promise((resolve, reject) => {
                database.all(sql, [], (err, rows) => (err ? reject(err) : resolve(rows || [])));
            });
            try {
                const [referencePrices, ruleRows] = await Promise.all([
                    queryAll(`
                        SELECT category, brand, model, price_ntd, offer_type, notes, source_file, imported_at
                        FROM hardware_reference_prices
                        WHERE price_ntd > 0
                        ORDER BY imported_at ASC, category ASC, price_ntd ASC
                    `),
                    queryAll(`
                        SELECT formula_key, category, config_json, source_name, updated_at
                        FROM valuation_formula_rules
                    `)
                ]);

                const valuationRules = {};
                const formulas = {};
                for (const row of ruleRows) {
                    try {
                        const parsed = JSON.parse(row.config_json);
                        formulas[row.formula_key] = parsed;
                        valuationRules[row.formula_key] = {
                            category: row.category,
                            config: parsed,
                            sourceName: row.source_name,
                            updatedAt: row.updated_at
                        };
                    } catch (_) {
                        // 略過無法解析的 JSON
                    }
                }

                const { usedSummary, soldSummary, latestRecordedAt } = await db.getUsedAndSoldMarketSummary();
                const latestDataVersion = [
                    latestRecordedAt || '',
                    referencePrices.length,
                    usedSummary.length,
                    soldSummary.length
                ].join('|');

                sendJson(res, 200, {
                    success: true,
                    latestDataVersion,
                    updatedAt: latestRecordedAt || new Date().toISOString(),
                    referencePrices,
                    valuationRules,
                    // 折價幅度分析的型號選單不列這些型號（原價屋快照找不到完全相符的商品）；其他圖表與估價照常使用參考價。
                    discountExclusions: HOMEPAGE_DISCOUNT_EXCLUSIONS.map(({ category, brand, model }) => ({ category, brand, model })),
                    usedMarket: {
                        summary: usedSummary,
                        soldSummary
                    },
                    data: { referencePrices, formulas }
                });
            } catch (err) {
                console.error('❌ 圖表資料讀取失敗:', err);
                sendJson(res, 500, { success: false, message: '無法讀取硬體參考價格資料庫' });
            } finally {
                database.close();
            }
            return;
        }
        // 若找不到上述路徑，記得要關閉資料庫連線避免佔用
        database.close();
    }
    // 需求推薦 API
    if (pathname === '/api/recommend' && req.method === 'POST') {
        setCorsHeaders(res);
        try {
            const options = await parseJsonBody(req);
            if (!['desktop', 'laptop', 'component'].includes(options.productType)) {
                return sendJson(res, 400, {
                    success: false,
                    message: '商品種類僅支援套裝主機、筆記型電腦、CPU 或顯卡'
                });
            }
            if (options.productType === 'component' && !['cpu', 'gpu'].includes(options.componentType)) {
                return sendJson(res, 400, { success: false, message: 'componentType 必須明確指定 cpu 或 gpu' });
            }
            if (options.condition !== undefined && !['new', 'used'].includes(options.condition)) {
                return sendJson(res, 400, { success: false, message: '商品狀況僅支援全新或二手' });
            }
            const result = await getRecommendationsWithMeta(options);
            sendJson(res, 200, result);
        } catch (error) {
            console.error('❌ API 推薦處理發生錯誤:', error);
            if (!res.headersSent) {
                sendJson(res, isBodyTooLarge(error) ? 413 : 500, {
                    success: false,
                    message: isBodyTooLarge(error) ? error.message : '伺服器內部錯誤'
                });
            }
        }

    } else if (pathname === '/api/valuation/model-options' && req.method === 'GET') {
        setCorsHeaders(res);
        try {
            const category = String(parsedUrl.searchParams.get('category') || '').trim().toLowerCase();
            if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(category)) {
                return sendJson(res, 400, { success: false, message: '不支援這個硬體分類。' });
            }
            const data = await db.HardwareCatalog.listModels({ category });
            sendJson(res, 200, { success: true, data });
        } catch (error) {
            console.error('❌ 型號清單載入失敗:', error);
            sendJson(res, 500, { success: false, message: '型號清單暫時無法載入。' });
        }

    } else if (pathname === '/api/valuation/models' && req.method === 'GET') {
        setCorsHeaders(res);
        try {
            const category = String(parsedUrl.searchParams.get('category') || '').trim().toLowerCase();
            const query = String(parsedUrl.searchParams.get('q') || '').trim();
            const brand = String(parsedUrl.searchParams.get('brand') || '').trim();
            if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(category)) {
                return sendJson(res, 200, { success: true, data: [] });
            }
            if (!query) return sendJson(res, 200, { success: true, data: [] });
            const data = await db.HardwareCatalog.searchModels({
                category,
                brand,
                query,
                limit: parsedUrl.searchParams.get('limit')
            });
            sendJson(res, 200, { success: true, data });
        } catch (error) {
            console.error('❌ 型號查詢失敗:', error);
            sendJson(res, 500, { success: false, message: '型號資料暫時無法查詢。' });
        }

    } else if (pathname === '/api/valuation' && req.method === 'POST') {
        setCorsHeaders(res);
        try {
            const payload = await parseJsonBody(req);
            const requiredFields = ['category', 'model', 'elapsedMonths'];
            const missingField = requiredFields.find(field => payload[field] === undefined || payload[field] === null || payload[field] === '');
            if (missingField) {
                return sendJson(res, 400, { success: false, message: '估價資料不完整，請檢查所有必填欄位。' });
            }
            const category = String(payload.category).trim().toLowerCase();
            const brand = String(payload.brand || '').trim();
            const allowedCategories = new Set(['cpu', 'gpu', 'motherboard', 'ram']);
            const inputLabels = {
                model: '完整型號', originalPrice: '新品參考價',
                totalWarrantyMonths: '保固總月數', elapsedMonths: '已使用月數'
            };
            const oversizedField = Object.keys(inputLabels).find(
                field => String(payload[field] ?? '').length > 100
            );
            if (oversizedField) {
                return sendJson(res, 400, {
                    success: false, message: `${inputLabels[oversizedField]}不可超過 100 字。`
                });
            }
            const originalPrice = Number(payload.originalPrice);
            const hasSubmittedPrice = Number.isFinite(originalPrice) && originalPrice > 0;
            const submittedWarrantyMonths = payload.totalWarrantyMonths === undefined || payload.totalWarrantyMonths === ''
                ? null
                : Number(payload.totalWarrantyMonths);
            const elapsedMonths = Number(payload.elapsedMonths);
            if (!allowedCategories.has(category)) {
                return sendJson(res, 400, { success: false, message: '不支援這個硬體分類。' });
            }
            if (!Number.isFinite(elapsedMonths) || elapsedMonths < 0) {
                return sendJson(res, 400, { success: false, message: '已過月份不可小於 0。' });
            }
            if (category !== 'ram' && submittedWarrantyMonths !== null &&
                (!Number.isFinite(submittedWarrantyMonths) || submittedWarrantyMonths < 0)) {
                return sendJson(res, 400, { success: false, message: '保固總月數不可小於 0。' });
            }
            if (category === 'cpu' && isLegacyIntelCoreCpuModel(payload.model)) {
                return sendJson(res, 400, { success: false, message: UNSUPPORTED_MODEL_MESSAGE });
            }
            const extensionRegistered = ['yes', 'no', 'unknown'].includes(payload.extensionRegistered)
                ? payload.extensionRegistered
                : 'unknown';
            const resolved = await db.HardwareCatalog.resolveValuationInput({
                category,
                brand,
                model: payload.model,
                modelId: payload.modelId,
                strictModelMatch: payload.strictModelMatch === true,
                elapsedMonths,
                extensionRegistered
            });
            const warranty = category === 'ram' || submittedWarrantyMonths === null
                ? resolved.warranty
                : {
                    ...resolved.warranty,
                    type: 'months',
                    baseMonths: submittedWarrantyMonths,
                    extensionMonths: 0,
                    totalMonths: submittedWarrantyMonths,
                    elapsedMonths,
                    remainingMonths: Math.max(submittedWarrantyMonths - elapsedMonths, 0),
                    expiredByMonths: Math.max(elapsedMonths - submittedWarrantyMonths, 0),
                    isExpired: elapsedMonths > submittedWarrantyMonths,
                    extensionAvailable: false,
                    registrationRequired: false,
                    registrationApplied: false,
                    matchLevel: 'user_input',
                    note: '保固期限由使用者輸入，最終仍以購買證明與原廠判定為準。'
                };
            const formulaConfig = await db.getValuationFormulaConfig();
            const nvidiaCandidate = category === 'gpu' && !resolved.gpuPricing &&
                isNvidiaGpuModel(payload.model, resolved.model && resolved.model.manufacturer);
            const hasNvidiaFormula = nvidiaCandidate && Boolean(getNvidiaGpuPricingProfile(
                payload.model, warranty.totalMonths, formulaConfig.nvidiaGpu
            ));
            if (!resolved.gpuPricing && !resolved.cpuPricing && !resolved.referencePrice && (!Number.isFinite(originalPrice) || originalPrice <= 0)) {
                return sendJson(res, 400, { success: false, message: '新品參考價需大於 0。' });
            }
            const formulaInput = {
                category,
                brand: resolved.canonicalBrand || brand,
                model: resolved.model && resolved.model.manufacturer !== 'NVIDIA'
                    ? resolved.model.canonicalModel : String(payload.model).trim(),
                modelId: resolved.model ? resolved.model.id : null,
                originalPrice,
                elapsedMonths,
                totalWarrantyMonths: warranty.totalMonths,
                remainingWarrantyMonths: warranty.remainingMonths,
                isWarrantyExpired: warranty.isExpired,
                extensionRegistered,
                condition: 'good',
                details: payload.details && typeof payload.details === 'object' ? payload.details : {},
                formulaConfig
            };
            if (resolved.gpuPricing) {
                const gpuReferencePrice = hasSubmittedPrice
                    ? originalPrice
                    : resolved.referencePrice?.priceNtd ?? resolved.gpuPricing.launchPriceNtd;
                formulaInput.gpuPricing = {
                    ...resolved.gpuPricing,
                    launchPriceNtd: gpuReferencePrice
                };
                formulaInput.originalPrice = gpuReferencePrice;
            } else if (resolved.cpuPricing) {
                formulaInput.cpuPricing = resolved.cpuPricing;
                formulaInput.originalPrice = hasSubmittedPrice
                    ? originalPrice
                    : resolved.cpuPricing.referencePriceNtd;
            } else if (resolved.referencePrice) {
                formulaInput.originalPrice = hasSubmittedPrice
                    ? originalPrice
                    : resolved.referencePrice.priceNtd;
            }

            if (payload.marketDeals !== undefined && !validMarketDeals(payload.marketDeals)) {
                return sendJson(res, 400, { success: false, message: 'marketDeals 需要有效的 elapsedMonths 與正數 price。' });
            }
            const catalog = await db.valuationSampleCatalog(category);
            const stored = catalog.find(item => item.id === formulaInput.modelId);
            const samples = payload.marketDeals ?? stored?.samples ?? [];
            const targetModel = resolved.model?.canonicalModel || formulaInput.model;
            const targetTaxonomy = extractHardwareTaxonomy({
                category,
                model: targetModel,
                manufacturer: resolved.model?.manufacturer || brand,
                series: resolved.model?.series || '',
                gen: resolved.gpuPricing?.generation ?? null,
                vramGb: resolved.gpuPricing?.vramGb ?? null
            });
            const target = {
                category,
                model: targetModel,
                manufacturer: resolved.model?.manufacturer || brand,
                series: resolved.model?.series || '',
                chipVendor: targetTaxonomy.chipVendor,
                chipFamily: targetTaxonomy.chipFamily,
                gen: targetTaxonomy.gen,
                vramGb: targetTaxonomy.vramGb,
                launchPrice: formulaInput.originalPrice,
                elapsedMonths
            };
            let pricingResult = null;
            try {
                pricingResult = await estimateFromMarket(
                    target,
                    samples,
                    catalog,
                    payload.marketDeals !== undefined ? 'request' : (stored?.source || 'none')
                );
            } catch (error) {
                if (!(error instanceof RangeError)) throw error;
                return sendJson(res, 400, { success: false, message: error.message });
            }
            if (!pricingResult && category === 'gpu' && !resolved.gpuPricing && !hasNvidiaFormula) {
                return sendJson(res, 400, {
                    success: false, message: UNSUPPORTED_MODEL_MESSAGE
                });
            }

            let fallbackReason = null;
            if (!pricingResult && nvidiaCandidate) {
                pricingResult = calculateNvidiaGpuValuation(formulaInput);
            }
            const valuationApiUrl = category === 'ram'
                ? ''
                : String(process.env.VALUATION_API_URL || '').trim();
            if (valuationApiUrl && !pricingResult) {
                const headers = { 'Content-Type': 'application/json' };
                const valuationApiKey = String(process.env.VALUATION_API_KEY || '').trim();
                if (valuationApiKey) headers.Authorization = `Bearer ${valuationApiKey}`;
                const controller = new AbortController();
                const timeout = setTimeout(() => controller.abort(), Number(process.env.VALUATION_TIMEOUT_MS || 15000));
                try {
                    const upstream = await fetch(valuationApiUrl, {
                        method: 'POST', headers, body: JSON.stringify(formulaInput), signal: controller.signal
                    });
                    const result = await upstream.json();
                    if (!upstream.ok || !Number.isFinite(Number(result.price))) {
                        throw new Error(result.message || `HTTP ${upstream.status}`);
                    }
                    pricingResult = {
                        success: true,
                        pricingMode: process.env.VALUATION_PRICING_MODE === 'official' ? 'official' : 'test',
                        warning: process.env.VALUATION_PRICING_MODE === 'official' ? null : TEST_WARNING,
                        price: Math.max(0, Math.round(Number(result.price))),
                        range: result.range || {
                            min: Math.max(0, Math.round(Number(result.price) * 0.9)),
                            max: Math.max(0, Math.round(Number(result.price) * 1.1))
                        }
                    };
                } catch (error) {
                    fallbackReason = '外部定價服務目前無法使用，已改用測試公式。';
                    console.error('❌ 外部定價服務失敗，改用測試公式:', error.message);
                } finally {
                    clearTimeout(timeout);
                }
            }
            if (!pricingResult) pricingResult = calculateValuation(formulaInput);
            if (!pricingResult.aiReview) {
                const { reviewValuation } = require('../src/services/valuation-ai-reviewer');
                const { price, range } = pricingResult;
                const radius = price > 0 ? Math.max(price - range.min, range.max - price) / price : null;
                pricingResult.blending = { z: 0, formulaWeight: 1, radius, sampleCount: 0 };
                pricingResult.confidence = 0;
                pricingResult.aiReview = await reviewValuation(
                    { model: target.model, elapsedMonths, price, range },
                    '無可用行情與代理曲線，採用既有估價流程。'
                );
            }
            sendJson(res, 200, {
                ...pricingResult,
                fallbackReason,
                hardware: {
                    matched: Boolean(resolved.model),
                    matchLevel: resolved.model ? 'exact_model' : 'category_default',
                    requestedModel: String(payload.model).trim(),
                    canonicalBrand: resolved.canonicalBrand || brand,
                    canonicalModel: resolved.model ? resolved.model.canonicalModel : String(payload.model).trim(),
                    manufacturer: resolved.model ? resolved.model.manufacturer : null,
                    series: resolved.model ? resolved.model.series : null,
                    cpuPricing: resolved.cpuPricing || null
                },
                    warranty,
                formulaInput
            });
        } catch (error) {
            console.error('❌ 估價處理失敗:', error);
            sendJson(res, isBodyTooLarge(error) ? 413 : 500, {
                success: false,
                message: isBodyTooLarge(error) ? error.message : '估價資料處理失敗，請稍後再試。'
            });
        }

    } else if (pathname === '/api/chat/status' && req.method === 'GET') {
        try {
            const aiService = require('./AiService');
            sendJson(res, 200, await aiService.getStatus());
        } catch (error) {
            sendJson(res, 200, { available: false, model: process.env.OLLAMA_MODEL || 'llama3.1:8b' });
        }

    } else if ((pathname === '/api/chat' || pathname === '/api/chat/') && req.method === 'POST') {
        setCorsHeaders(res);
        // log incoming request for debugging client 403 issues
        try {
            console.log('→ Incoming /api/chat request', { url: req.url, method: req.method, headers: req.headers });
            const aiService = require('./AiService');
            await aiService.handle(req, res, parsedUrl);
        } catch (error) {
            console.error('❌ /api/chat delegate error:', error);
            sendJson(res, 500, { success: false, message: 'AI 聊天服務發生錯誤' });
        }

    } else if (isLegacyApiPath(pathname)) {
        setCorsHeaders(res);
        sendJson(res, 404, { success: false, message: '此功能已停止提供' });

    } else if (LEGACY_PAGE_ROUTES.has(pathname)) {
        res.writeHead(302, { Location: '/' });
        res.end();

    } else if (pathname.startsWith('/uploads/products/')) {
        sendJson(res, 404, { success: false, message: '檔案不存在' });

    }// 爬蟲 API 路由
    else if (pathname === '/api/scrape' && req.method === 'GET') {
        setCorsHeaders(res);
        const keyword = parsedUrl.searchParams.get('keyword');
        if (!keyword) {
            return sendJson(res, 400, { success: false, message: '請輸入搜尋關鍵字' });
        }

        const rateLimit = checkScrapeRateLimit(req);
        if (!rateLimit.allowed) {
            res.setHeader('Retry-After', String(rateLimit.retryAfterSeconds));
            return sendJson(res, 429, {
                success: false,
                message: '查詢過於頻繁，請稍後再試。'
            });
        }

        try {
            console.log(`[系統] 收到搜尋請求: ${keyword}`);
            const rawPlatformParam = parsedUrl.searchParams.get('platform') || 'all';
            const requestedPlatforms = String(rawPlatformParam).split(',').map(s => s.trim()).filter(Boolean);
            const soldOnlyKeys = new Set(['ebay_sold', 'coolaler']);
            const corePlatformsList = requestedPlatforms.filter(p => !soldOnlyKeys.has(p));
            const corePlatformParam = rawPlatformParam === 'all'
                ? 'all'
                : corePlatformsList.join(',');

            const options = {
                keyword,
                platforms: corePlatformParam,
                exclude: parsedUrl.searchParams.get('exclude') || '',
                precise: parsedUrl.searchParams.get('precise') === '1',
                include: parsedUrl.searchParams.get('include') || '',
                categories: parsedUrl.searchParams.get('categories') || '',
                condition: parsedUrl.searchParams.get('condition') || 'all'
            };
            const result = (rawPlatformParam === 'all' || corePlatformsList.length > 0)
                ? await searchProductsWithMeta(options)
                : { items: [], data: [], meta: { updatedAt: new Date().toISOString() } };
            const itemsList = Array.isArray(result.data) ? result.data : (Array.isArray(result.items) ? result.items : []);
            const supplementPlatforms = requestedPlatforms.filter(p => p !== 'ptt');
            const soldItems = await fetchSoldListingsSupplement(keyword, supplementPlatforms);
            const mergedItems = [...itemsList, ...soldItems];
            if (Array.isArray(result.data)) result.data = mergedItems;
            else if (Array.isArray(result.items)) result.items = mergedItems;
            else result.items = mergedItems;

            sendJson(res, 200, { success: true, ...result });
            // Judged after the reply is sent, so archiving never delays the search.
            setImmediate(() => archiveUsedListings(mergedItems, keyword).catch(() => {}));
            return;
        } catch (error) {
            console.error('❌ API 市價查詢發生錯誤:', error);
            return sendJson(res, 500, { success: false, message: '伺服器內部錯誤' });
        }
    }
    // 市價歷史快照查看時，用現在的規則重新判斷露天商品是全新、二手或該排除。
    else if (pathname === '/api/ruten-condition' && req.method === 'POST') {
        setCorsHeaders(res);
        try {
            const payload = await parseJsonBody(req);
            const names = Array.isArray(payload.names) ? payload.names.slice(0, 100) : [];
            return sendJson(res, 200, { success: true, conditions: names.map(name => rutenCondition({ name: String(name || '') })) });
        } catch (error) {
            if (isBodyTooLarge(error)) return sendJson(res, 413, { success: false, message: error.message });
            return sendJson(res, 400, { success: false, message: '請求格式錯誤' });
        }
    }
    // 市價歷史快照查看時，用現在的精準單件規則重新判斷哪些商品能畫進圖表；整組一起判斷，價格檢查才和查詢時一致。
    else if (pathname === '/api/market-chart' && req.method === 'POST') {
        setCorsHeaders(res);
        try {
            const payload = await parseJsonBody(req, { maxBytes: 1024 * 1024 });
            const keyword = String(payload.keyword || '').trim();
            if (!keyword || keyword.length > 80 || !Array.isArray(payload.items) || payload.items.length > 1000) {
                return sendJson(res, 400, { success: false, message: '請求格式錯誤' });
            }
            return sendJson(res, 200, { success: true, ...marketChartFlags(payload.items, { keyword, exclude: String(payload.exclude || '') }) });
        } catch (error) {
            if (isBodyTooLarge(error)) return sendJson(res, 413, { success: false, message: error.message });
            return sendJson(res, 400, { success: false, message: '請求格式錯誤' });
        }
    }else if (pathname === '/favicon.ico') {
        res.writeHead(204);
        res.end();

    // --- 靜態檔案路由 (網頁前端路由) ---
    } else {
        let filePath = path.join(__dirname, pathname === '/' ? 'index.html' : pathname);
        if (pathname === '/scrape') filePath = path.join(__dirname, 'scrape.html');
        else if (pathname === '/recommend') filePath = path.join(__dirname, 'recommend.html');
        else if (pathname === '/tools') filePath = path.join(__dirname, 'tools.html');
        else if (pathname === '/valuation') filePath = path.join(__dirname, 'valuation.html');
        // 本機測試（localhost、區網手機）用紅色分頁圖示，好和 Render 上的正式網站（紫色）分辨；Render 會設定 RENDER 環境變數。
        else if (pathname === '/assets/laptop-favicon.png' && !process.env.RENDER) filePath = path.join(__dirname, 'assets', 'laptop-favicon-local.png');
        const safeFilePath = path.resolve(filePath);
        if (!safeFilePath.startsWith(PUBLIC_DIR + path.sep) && safeFilePath !== PUBLIC_DIR) {
            res.writeHead(403);
            res.end('Forbidden');
            return;
        }

        const ext = path.extname(safeFilePath);
        if (isBlockedStaticFile(safeFilePath)) {
            res.writeHead(403);
            res.end('Forbidden');
            return;
        }

        const contentType = {
            '.html': 'text/html',
            '.css': 'text/css',
            '.js': 'text/javascript',
            '.svg': 'image/svg+xml',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.webp': 'image/webp'
        }[ext] || 'text/plain';

        fs.readFile(safeFilePath, (err, data) => {
            if (err) {
                res.writeHead(404);
                res.end('File not found');
            } else {
                res.writeHead(200, { 'Content-Type': contentType });
                res.end(data);
            }
        });
    }
});

// --- 啟動伺服器 ---
//安裝 npm install dotenv
//GitHub\NMDWSM\public> node server.js
server.listen(PORT, () => {
    const stopMarketMaintenance = require('../src/services/market-lifecycle').getMarketLifecycle().start(searchProductsWithMeta);
    server.once('close', stopMarketMaintenance);
    databaseReady.then(() => {
        let updatingExchangeRate = false;
        const updateExchangeRate = async () => {
            if (updatingExchangeRate) return;
            updatingExchangeRate = true;
            try {
                const exchangeRate = await getUsdNtdRate();
                console.log(`[匯率] USD/TWD ${exchangeRate.rate}；來源：${exchangeRate.source}；牌告日：${exchangeRate.quoteDate || '未提供'}`);
            } catch (error) {
                console.warn(`[匯率] 每日更新失敗：${error.message}`);
            } finally {
                updatingExchangeRate = false;
            }
        };

        void updateExchangeRate();
        const exchangeRateTimer = setInterval(updateExchangeRate, EXCHANGE_RATE_DAY_MS);
        exchangeRateTimer.unref();

        const firstUsedCrawlTimer = setTimeout(runUsedPriceBackgroundCrawl, 15000);
        firstUsedCrawlTimer.unref();
        const repeatUsedCrawlTimer = setInterval(runUsedPriceBackgroundCrawl, USED_CRAWL_INTERVAL_MS);
    });
    console.log(`
    ==========================================
    🌟 伺服器已啟動！
    ▶️ 測試首頁: http://localhost:${server.address().port}
    ▶️ 測試 API: http://localhost:${server.address().port}/api
    ▶️ 工具頁面: http://localhost:${server.address().port}/tools
    ==========================================
    `);
});}
