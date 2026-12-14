const test = require('node:test');
const assert = require('node:assert/strict');
const {
  eligible, fixedPrice, parsePttArticle, parseYahoo, searchUsedProducts
} = require('../src/services/used-search');
const { createDailyPttSearch, isRecentPttArticle, DAY_MS } = require('../src/services/ptt-market-cache');
const { mobile01Url, mobile01Links, mobile01ListRows, parseMobile01Detail, searchMobile01Catalog, withoutBaitModels } = require('../src/services/mobile01-market');
const { crawlForums, mergeIndex } = require('../src/services/mobile01-index');

// A Mobile01 category page: the listing table, plus hot-item cards and a side ad that link to other categories.
function mobileList(rows, { hot = [] } = {}) {
  const row = ({ id, name, mode = '直購', price = '5,400元', exchange = false }) => `<div class="l-listTable__tr">
    <div class="l-listTable__td"><div class="l-sideList"><div class="u-ellipsis--two">${exchange ? '<span class="o-hashtag is-mini is-exchange">交換</span>' : ''}
      <a href="/marketcommodity.php?id=${id}" class="c-link">${name}</a></div></div></div>
    <div class="l-listTable__td l-listTable__td--author--md">${mode}</div>
    <div class="l-listTable__td l-listTable__td--dollarRange">${price}</div>
    <div class="l-listTable__td l-listTable__td--quantity">0</div>
    <div class="l-listTable__td l-listTable__td--date">2027-01-09</div></div>`;
  return `<title>中央處理器 - 小惡魔市集 - Mobile01</title>
    <div class="l-hotCardGroup">${hot.map(id => `<a href="/marketcommodity.php?id=${id}">熱門 SSD</a>`).join('')}</div>
    <div class="l-listTable"><div class="l-listTable__tr"><div class="l-listTable__td">商品名稱</div><div class="l-listTable__td">商品模式</div></div>
    ${rows.map(row).join('')}</div>
    <div class="l-content__side"><a href="/marketcommodity.php?id=9">雪鏡</a></div>`;
}

const pttLink = epoch => `https://www.ptt.cc/bbs/HardwareSale/M.${Math.floor(epoch / 1000)}.A.001.html`;
const pttUrl = pttLink(Date.now() - DAY_MS);
test('PTT stops article checks at the batch deadline and never returns unchecked listings', async () => {
  const axios = require('axios');
  const original = axios.get;
  let started = 0;
  axios.get = async (url, options) => {
    if (url.includes('/search?')) return { data: `<div class="btn-group-paging"></div>${Array.from({ length: 13 }, (_, i) => `<div class="r-ent"><div class="title"><a href="${pttLink(Date.now() - (i === 12 ? 91 * DAY_MS : (i + 1) * 1000))}">[賣/台北] RTX 4060</a></div></div>`).join('')}` };
    started++;
    return new Promise((resolve, reject) => {
      if (options.signal.aborted) return reject(Error('aborted'));
      options.signal.addEventListener('abort', () => reject(Error('aborted')), { once: true });
    });
  };
  // AbortSignal.timeout alone does not keep Node's event loop alive in this mock.
  const keepAlive = setInterval(() => {}, 1000);
  try {
    const { searchPttDirect } = require('../src/services/used-search');
    const result = await searchPttDirect('RTX 4060', { timeoutMs: 30 });
    assert.equal(result.items.length, 0);
    assert.equal(result.verificationFailed, 12);
    assert.equal(started, 3);
    assert.match(result.failureMessage, /逾時/);
  } finally { clearInterval(keepAlive); axios.get = original; }
});
test('PTT reports gateway failures separately from source failures and empty results', async () => {
  const cases = [
    [{ searchStage: 'gateway', code: 'ENOTFOUND' }, /通道網址無法解析/],
    [{ searchStage: 'gateway', code: 'ECONNREFUSED' }, /gateway 與通道/],
    [{ searchStage: 'gateway', response: { status: 401 } }, /驗證失敗/],
    [{ searchStage: 'gateway', response: { status: 502, data: { error: '本機無法讀取PTT，請稍後再試。' } } }, /已連線，但無法讀取商品來源/],
    [{ searchStage: 'gateway', response: { status: 530 } }, /gateway 與通道/],
    [{ code: 'ECONNRESET' }, /PTT 來源連線失敗/]
  ];
  for (const [error, expected] of cases) {
    const result = await searchUsedProducts({ keyword: '14700', platforms: 'ptt' }, { searchers: { ptt: async () => { throw error; } } });
    assert.equal(result.meta.sourceStatus.ptt.status, 'unavailable');
    assert.match(result.meta.sourceStatus.ptt.message, expected);
    assert.doesNotMatch(result.meta.sourceStatus.ptt.message, /瀏覽器/);
  }
  const empty = await searchUsedProducts({ keyword: '14700', platforms: 'ptt' }, { searchers: { ptt: async () => ({ items: [], scanned: 0 }) } });
  assert.equal(empty.meta.sourceStatus.ptt.status, 'empty');
});
function article(price, condition = '正常使用兩年') {
  return `<div id="main-content"><div class="article-metaline">作者</div>◎硬體型號：RTX 4060
    ◎欲售價格：${price}
    ◎品樣狀況：${condition}
    <div class="push">推文</div></div>`;
}

test('PTT article parser rejects sold, new and ambiguous prices', () => {
  const title = '[賣/臺北/面交] RTX 4060';
  const sold = parsePttArticle(article('7,200 (已售出)'), title, pttUrl);
  assert.equal(sold, null);
  const range = parsePttArticle(article('7,000 / 8,000'), title, pttUrl);
  assert.equal(range, null);
  const used = parsePttArticle(article('7,200'), title, pttUrl);
  assert.equal(used.price, 7200);
  assert.equal(eligible(used, 'RTX 4060'), true);
  assert.equal(eligible(parsePttArticle(article('7,200', '全新未拆封'), title, pttUrl), 'RTX 4060'), false);
});

test('used search excludes sold, brand-new, variable, multi-model and purchase posts', async () => {
  const make = (name, price = 7000) => ({ verified: true, source: 'carousell', platform: '旋轉拍賣', name, price, url: `https://tw.carousell.com/p/${encodeURIComponent(name)}`, evidence: name });
  const candidates = [
    make('二手 RTX 4060 顯示卡'),
    make('二手 RTX 4060 已售出'),
    make('全新 RTX 4060'),
    make('二手 RTX 4060 議價'),
    make('二手 RTX 4060 4070 4080 多款'),
    make('回收二手 RTX 4060', 300)
  ];
  const result = await searchUsedProducts({ keyword: 'RTX 4060', platforms: 'carousell,ptt' }, {
    searchers: { carousell: async () => candidates, ptt: async () => { throw new Error('HTTP 403'); } }
  });
  assert.deepEqual(result.data.map(item => item.name), ['二手 RTX 4060 顯示卡']);
  assert.equal(result.meta.sourceStatus.ptt.status, 'unavailable');
  assert.equal(result.meta.sourceStatus.carousell.count, 1);
});

test('Yahoo auction parser keeps fixed-price used cards and rejects bidding', () => {
  const html = `<a href="https://tw.bid.yahoo.com/item/10001"><img alt="二手 RTX 4060 顯示卡"><span class="sc-1kltuah-2">$7,200</span></a>
    <a href="https://tw.bid.yahoo.com/item/10002"><img alt="二手 RTX 4060 顯示卡 競標"><span class="sc-1kltuah-2">$1,000</span>出價 2 次</a>`;
  const items = parseYahoo(html);
  assert.equal(items.length, 1);
  assert.equal(items[0].price, 7200);
  assert.equal(eligible(items[0], 'RTX 4060'), true);
});

test('precise used search requires the keyword phrase rather than scattered words', async () => {
  const item = { verified: true, source: 'carousell', platform: '旋轉拍賣', name: '二手 Intel Core i5 CPU', evidence: '二手', price: 2000, url: 'https://tw.carousell.com/p/1' };
  const searchers = { carousell: async () => [item] };
  const loose = await searchUsedProducts({ keyword: 'Intel i5', platforms: 'carousell' }, { searchers });
  const precise = await searchUsedProducts({ keyword: 'Intel i5', platforms: 'carousell', precise: true }, { searchers });
  assert.equal(loose.data.length, 1);
  assert.equal(precise.data.length, 0);
});

test('PTT template warnings and penalties do not become sold markers or prices', () => {
  const html = `<div id="main-content">
◎硬體型號： RTX4060 (禁止販售未拆封之物品，贈品除外)
◎欲售價格： (沒有明確價格或賣出後清空價格=水桶2m，售價高於原價=水桶1y+退文)
7500
◎品樣狀況： (購買日期、保固有無、使用狀況、配件完整性)
2025/04購買，升級換下，正常使用
◎實物照片：https://example.com/photo
</div>`;
  const result = parsePttArticle(html, '[賣/高雄/皆可] RTX4060', pttUrl);
  assert.equal(result.price, 7500);
  assert.equal(eligible(result, '4060'), true);
  assert.equal(parsePttArticle(html.replace('7500', '7500 (已售出)'), '[賣/高雄/皆可] RTX4060', pttUrl), null);
  assert.equal(parsePttArticle(html.replace('7500', '7500沒了'), '[賣/高雄/皆可] RTX4060', pttUrl), null);
  assert.equal(parsePttArticle(html.replace('7500', '7500\n8000'), '[賣/高雄/皆可] RTX4060', pttUrl), null);
});

test('PTT rejects old and future IDs even when a gateway lists them', async () => {
  const now = Math.floor(Date.now() / 1000) * 1000;
  assert.equal(isRecentPttArticle(pttLink(now - 90 * DAY_MS), now), true);
  assert.equal(isRecentPttArticle(pttLink(now - 90 * DAY_MS - 1000), now), false);
  assert.equal(isRecentPttArticle(pttLink(now + 1000), now), false);
  const candidate = url => ({ source: 'ptt', verified: true, name: 'RTX 4060', price: 7000, evidence: '二手', url });
  const query = { keyword: 'RTX 4060', platforms: 'ptt' };
  const result = await searchUsedProducts(query, {
    searchers: { ptt: async () => ({ items: [candidate(pttUrl), candidate(pttLink(now - 91 * DAY_MS))] }) }
  });
  assert.deepEqual(result.data.map(item => item.url), [pttUrl]);
});

test('PTT refreshes once per keyword in a rolling day and retries a failed refresh on the next search', async () => {
  let now = Date.parse('2026-12-10T00:00:00Z');
  let calls = 0;
  const edge = pttLink(now - 90 * DAY_MS);
  const lookup = createDailyPttSearch(async () => {
    calls++;
    if (calls === 2) throw new Error('PTT 上游失敗');
    return { items: [{ url: edge }] };
  }, { now: () => now });
  const first = await Promise.all([lookup('RTX 4060'), lookup('  rtx   4060  ')]);
  assert.equal(calls, 1);
  assert.deepEqual(first[0].items, [{ url: edge }]);
  now += 1000;
  assert.deepEqual((await lookup('RTX 4060')).items, []);
  assert.equal(calls, 1);
  now += DAY_MS - 1000;
  const query = { keyword: 'RTX 4060', platforms: 'ptt' };
  const options = { searchers: { ptt: lookup } };
  const failed = await searchUsedProducts(query, options);
  assert.equal(failed.meta.sourceStatus.ptt.status, 'unavailable');
  assert.match(failed.meta.sourceStatus.ptt.message, /上游失敗/);
  assert.deepEqual(failed.data, []);
  now += 1000;
  const retried = await searchUsedProducts(query, options);
  assert.equal(calls, 3);
  assert.notEqual(retried.meta.sourceStatus.ptt.status, 'unavailable');
  await searchUsedProducts(query, options);
  assert.equal(calls, 3);
});

test('a failed PTT refresh is never saved, and failures saved by older versions are ignored', async () => {
  const fs = require('node:fs');
  const os = require('node:os');
  const path = require('node:path');
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'ptt-cache-'));
  const file = path.join(dir, 'cache.json');
  const now = Date.parse('2026-12-10T00:00:00Z');
  try {
    let calls = 0;
    const failing = createDailyPttSearch(async () => { calls++; throw new Error('PTT 上游失敗'); }, { now: () => now, file });
    assert.match((await failing('RTX 4060')).refreshError, /上游失敗/);
    assert.equal(fs.existsSync(file), false);
    fs.writeFileSync(file, JSON.stringify([['rtx 4060', { checkedAt: now - 1000, result: { items: [], refreshError: '舊版失敗' } }]]));
    // The article is dated by the same fixed clock, so the test does not age with the calendar.
    const article = pttLink(now - DAY_MS);
    const lookup = createDailyPttSearch(async () => { calls++; return { items: [{ url: article }] }; }, { now: () => now, file });
    assert.deepEqual((await lookup('RTX 4060')).items, [{ url: article }]);
    assert.equal(calls, 2);
  } finally { fs.rmSync(dir, { recursive: true, force: true }); }
});

test('only a seller reply marks a PTT listing as sold, and starting prices are excluded', () => {
  const title = '[賣/台北] RTX 4060';
  const html = article('7,200').replace('</div>◎硬體型號', '</div><div class="article-metaline"><span class="article-meta-tag">作者</span><span class="article-meta-value">seller (Seller)</span></div>◎硬體型號');
  const reply = author => html.replace('<div class="push">推文</div>', `<div class="push"><span class="push-userid">${author}</span><span class="push-content">: 已售出</span></div>`);
  assert.ok(parsePttArticle(reply('buyer'), title, pttUrl));
  assert.equal(parsePttArticle(reply('seller'), title, pttUrl), null);
  assert.equal(parsePttArticle(article('7,200元起'), title, pttUrl), null);
  assert.equal(parsePttArticle(article('7,200'), '[徵/台北] RTX 4060', pttUrl), null);
});

function mobileDetail({ condition = '中古', stock = 1, price = '5,400元', note = 'CPU 正常使用', buy = '<a id="buy">立即購買</a>', category = 17 } = {}) {
  const field = (label, value) => `<tr><td class="c-detail__title">${label}：</td><td class="c-detail__info">${value}</td></tr>`;
  return `<title>Intel Core i7-12700 CPU - Mobile01</title>
    <div class="c-breadCrumb"><a href="marketcommoditylist.php?c=${category}">類別</a></div>
    <table class="c-detail">${field('金額', `<span id="direct_price">${price}</span>`)}
    ${field('數量', `庫存${stock}件`)}${field('商品狀況', condition)}</table>
    ${buy}<div class="l-tab__container is-active">${note}</div>`;
}

test('Mobile01 verifies computer category, second-hand condition, live stock, and a single fixed price', () => {
  const url = mobile01Url('/marketcommodity.php?id=100&tracking=1');
  assert.equal(url, 'https://www.mobile01.com/marketcommodity.php?id=100');
  assert.equal(mobile01Url('https://example.com/marketcommodity.php?id=100'), null);
  const detail = parseMobile01Detail(mobileDetail(), fixedPrice);
  assert.equal(detail.price, 5400);
  assert.equal(eligible({ ...detail, source: 'mobile01', url }, 'i7 12700'), true);
  assert.equal(eligible({ ...detail, name: 'Intel i7-12700F CPU 12700可參考', source: 'mobile01', url }, 'i7 12700'), false);
  assert.equal(eligible({ ...detail, source: 'mobile01', url, evidence: '中古 可議價' }, 'i7 12700'), false);
  // Stock comes from the listing's 庫存 field, so sold words in the description do not drop it; a sold title does.
  assert.equal(eligible({ ...detail, source: 'mobile01', url, evidence: '中古 12/10已售出一組,目前剩一組' }, 'i7 12700'), true);
  assert.equal(eligible({ ...detail, source: 'mobile01', url, evidence: '中古 良品售出後,恕不接受任何理由退貨' }, 'i7 12700'), true);
  assert.equal(eligible({ ...detail, name: 'Intel Core i7-12700 CPU 已售出', source: 'mobile01', url }, 'i7 12700'), false);
  assert.equal(eligible({ ...detail, source: 'ptt', url: pttUrl, evidence: '二手 已售出' }, 'i7 12700'), false);
  for (const rejected of [{ condition: '新品' }, { stock: 0 }, { buy: '' }, { category: 33 },
    { price: '5,400～6,000元' }, { note: '依序為 5000～6000 元' }]) {
    assert.equal(parseMobile01Detail(mobileDetail(rejected), fixedPrice), null);
  }
});

test('Mobile01 uses permitted catalog pages and reports an access block on the listing', async () => {
  const urls = [];
  const mockGet = async value => {
    const url = new URL(value);
    urls.push(url.pathname);
    if (url.pathname === '/robots.txt') return { status: 200, data: 'User-agent: *\nDisallow: /marketsearch.php' };
    if (url.pathname === '/marketcommoditylist.php') {
      return { status: 200, data: mobileList([{ id: 100, name: 'i7-12700 CPU' }]) };
    }
    return { status: 403 };
  };
  const result = await searchMobile01Catalog('i7 12700', { matches: () => true, fixedPrice, get: mockGet, wait: async () => {},
    readIndex: () => null, state: { details: new Map(), cooldownUntil: 0 } });
  assert.deepEqual(urls, ['/robots.txt', '/marketcommoditylist.php', '/marketcommoditylist.php', '/marketcommodity.php']);
  assert.deepEqual(result.items, []);
  assert.equal(result.verificationFailed, 1);
  assert.match(result.failureMessage, /HTTP 403/);
});

test('Mobile01 reads only the listing table and skips exchange posts and auctions', () => {
  const html = mobileList([{ id: 1, name: 'Intel i7-12700 CPU', price: '8,500元' }, { id: 2, name: 'Intel i7-12700 CPU', exchange: true },
    { id: 3, name: '[交換] 三代i5桌機', price: '168元', exchange: true }, { id: 4, name: 'DDR4 32G', mode: '競標' }], { hot: [7, 8] });
  assert.deepEqual(mobile01Links(html).map(row => row.url), ['https://www.mobile01.com/marketcommodity.php?id=1']);
  const rows = mobile01ListRows(html);
  assert.deepEqual(rows.map(row => [row.price, row.mode, row.exchange, row.delistDate]),
    [[8500, '直購', false, '2027-01-09'], [5400, '直購', true, '2027-01-09'], [168, '直購', true, '2027-01-09'], [5400, '競標', false, '2027-01-09']]);
  assert.throws(() => mobile01Links('<title>小惡魔市集</title><a href="/marketcommodity.php?id=1">CPU</a>'), /格式無法驗證/);
});

test('Mobile01 descriptions that refuse bargaining or point to new goods stay eligible; real offers do not', () => {
  const url = mobile01Url('/marketcommodity.php?id=100');
  const listing = evidence => ({ ...parseMobile01Detail(mobileDetail(), fixedPrice), source: 'mobile01', url, evidence });
  for (const evidence of ['中古 9成9新 恕不議價', '中古 議價不回 勿浪費彼此時間', '中古 此為二手物品,若很在意外觀,請購買新品、勿下標',
    '中古 1150中古拆機良品 / 附非新品原廠銅底風扇', '中古 保固2028.3月.31.公司貨 盒裝含全新風扇. 主機板 B760 WIFI D5 (附W11 PRO序號+全新塔扇)主機板合購只要11000', '中古 CPU 附全新原廠散熱器']) {
    assert.equal(eligible(listing(evidence), 'i7 12700'), true, evidence);
  }
  for (const evidence of ['中古 很多人都來議價,我也會接受', '中古 全新未拆封終身保固', '中古 可議價', '中古 全新品 附全新風扇', '中古 全新風扇未拆']) {
    assert.equal(eligible(listing(evidence), 'i7 12700'), false, evidence);
  }
  assert.equal(eligible({ ...listing('二手 恕不議價'), source: 'ptt', url: pttUrl }, 'i7 12700'), false);
});

test('Mobile01 index crawls the part forums politely and keeps earlier rows through gaps', async () => {
  const requested = [], waits = [];
  const page = n => mobileList(Array.from({ length: n }, (_, i) => ({ id: requested.length * 100 + i, name: `DDR4 32G 第${i}條` })));
  const get = async url => {
    const { pathname, search } = new URL(url);
    requested.push(pathname + search);
    if (pathname === '/robots.txt') return { status: 200, data: 'User-agent: *\nCrawl-delay: 8\nDisallow: /marketsearch.php' };
    if (search === '?f=296') return { status: 200, data: page(12) };
    if (search === '?f=296&p=2') return { status: 200, data: page(3) };
    if (search === '?f=298') return { status: 200, data: mobileList([{ id: 900, name: 'RTX 4070', exchange: true }, { id: 901, name: 'RTX 4070' }]) };
    return { status: 429, data: '' };
  };
  const now = Date.parse('2026-12-11T01:00:00Z');
  const result = await crawlForums({ get, wait: async ms => { waits.push(ms); }, now: () => now });
  assert.deepEqual(requested, ['/robots.txt', '?f=296', '?f=296&p=2', '?f=298', '?f=488'].map(path => path.startsWith('?') ? `/marketcommoditylist.php${path}` : path));
  assert.ok(waits.every(ms => ms >= 8000));
  assert.match(result.stopReason, /HTTP 429/);
  assert.deepEqual([result.scans.cpu.rows.length, result.scans.gpu.rows.length, result.scans.gpu.excluded.exchange], [15, 1, 1]);

  const hour = 3600_000;
  const old = (url, forum, ago) => ({ url, name: 'x', forum, firstSeenAt: now - 10 * 24 * hour, lastSeenAt: now - ago });
  const previous = { version: 1, listings: [old('https://www.mobile01.com/marketcommodity.php?id=901', 'gpu', 24 * hour),
    old('https://www.mobile01.com/marketcommodity.php?id=950', 'gpu', 30 * hour), old('https://www.mobile01.com/marketcommodity.php?id=951', 'gpu', 50 * hour),
    old('https://www.mobile01.com/marketcommodity.php?id=960', 'motherboard', 60 * hour), old('https://www.mobile01.com/marketcommodity.php?id=961', 'motherboard', 80 * hour)] };
  const index = mergeIndex(previous, result);
  const ids = forum => index.listings.filter(row => row.forum === forum).map(row => row.url.split('=')[1]).sort();
  assert.equal(index.complete, false);
  assert.deepEqual([index.forums.cpu.complete, index.forums.gpu.complete, index.forums.motherboard.complete], [true, true, false]);
  assert.deepEqual(ids('gpu'), ['901', '950']);
  assert.deepEqual(ids('motherboard'), ['960']);
  assert.equal(index.listings.find(row => row.url.endsWith('=901')).firstSeenAt, now - 10 * 24 * hour);
});

test('Mobile01 titles drop the appended model list before matching', () => {
  for (const [title, cleaned] of [
    ['保內 超新代理 i5-12400 up to 4.4G 12700 13400 12600 13600 13500可參考', '保內 超新代理 i5-12400 up to 4.4G'],
    ['很新i7 12700 (支援AVX512) 無盒裝 up to 5G 12900K 13900 13700 13600可', '很新i7 12700 (支援AVX512) 無盒裝 up to 5G'],
    ['超新 保內 MSI微星Pro Z790-A WIFI D5 盒裝 Z690 B660 b760參考 b760參考', '超新 保內 MSI微星Pro Z790-A WIFI D5 盒裝'],
    ['很新 保2028 Intel i5 12490F無盒裝 up to 4.6G 13400F 13500 12500參考', '很新 保2028 Intel i5 12490F無盒裝 up to 4.6G'],
    ['技嘉 RTX 4070 WINDFORCE OC 12G', '技嘉 RTX 4070 WINDFORCE OC 12G'],
    ['DDR4 3200 16G 參考價 2500', 'DDR4 3200 16G 參考價 2500'],
    ['華碩 B760M 公版參考', '華碩 B760M 公版參考'],
    // Without '可參考', only models after the clock speed or after '非' are cut.
    ['保2028極新公司貨 盒裝 Intel I7-13700 up to 5.2G 12900K 13900 12700 13600K', '保2028極新公司貨 盒裝 Intel I7-13700 up to 5.2G'],
    ['MSI 微星 GTX1660 AERO ITX 6G OC 非 GTX1630 GTX1650 RTX2060', 'MSI 微星 GTX1660 AERO ITX 6G OC'],
    ['金士頓 Fury Beast 8Gx2 DDR5-5200 CL40 記憶體 8GB 兩條 非 4800 5600 6000 6400', '金士頓 Fury Beast 8Gx2 DDR5-5200 CL40 記憶體 8GB 兩條'],
    ['金士頓 DDR4 16G 2666 3200', '金士頓 DDR4 16G 2666 3200'],
    ['技嘉 B760M DS3H 支援 12400 13400 14400', '技嘉 B760M DS3H 支援 12400 13400 14400'],
    ['二手 i5 12400 6800', '二手 i5 12400 6800'],
    ['Intel i7-12700 up to 4.9G 盒裝', 'Intel i7-12700 up to 4.9G 盒裝']
  ]) assert.equal(withoutBaitModels(title), cleaned, title);
  const url = mobile01Url('/marketcommodity.php?id=100');
  const listing = name => ({ ...parseMobile01Detail(mobileDetail(), fixedPrice), name: withoutBaitModels(name), source: 'mobile01', url });
  assert.equal(eligible(listing('保內 超新代理 i5-12400 up to 4.4G 12700 13400 12600 13600 13500可參考'), 'i5-12400'), true);
  assert.equal(eligible(listing('保內 超新代理 i5-12400 up to 4.4G 12700 13400 12600 13600 13500可參考'), 'i7 12700'), false);
  const i713700 = listing('保2028極新公司貨 盒裝 Intel I7-13700 up to 5.2G 12900K 13900 12700 13600K');
  assert.equal(eligible(i713700, 'i7-13700'), true);
  assert.equal(eligible(i713700, 'i7-12700'), false);
  assert.equal(eligible(i713700, 'i9-12900K'), false);
});

test('Mobile01 search takes candidates from a fresh index, falls back to two pages, caches checks and backs off', async () => {
  const hour = 3600_000;
  let now = Date.parse('2026-12-11T02:00:00Z');
  const requested = [];
  let limited = false;
  const get = async value => {
    const url = new URL(value);
    requested.push(url.pathname + url.search);
    if (url.pathname === '/robots.txt') return { status: 200, data: 'User-agent: *\nDisallow: /marketsearch.php' };
    if (limited) return { status: 429, data: '' };
    if (url.pathname === '/marketcommoditylist.php') return { status: 200, data: mobileList([{ id: 100, name: 'Intel i7-12700 CPU' }]) };
    return { status: 200, data: mobileDetail() };
  };
  const row = (id, name, forum = 'cpu') => ({ url: `https://www.mobile01.com/marketcommodity.php?id=${id}`, name, forum });
  const index = { version: 1, builtAt: now - 2 * hour, forums: { cpu: { scannedAt: now - 2 * hour } },
    listings: [row(301, 'Intel i7-12700 CPU'), row(302, 'Intel i7-12700F CPU'), row(303, 'Intel i7-12700 盒裝'), row(304, 'i7-12700 主機板', 'motherboard')] };
  const state = { details: new Map(), cooldownUntil: 0 };
  const matches = (item, keyword) => item.name.includes(keyword.replace(' ', '-')) && !/12700F/.test(item.name);
  const search = (readIndex = () => index) => searchMobile01Catalog('i7 12700', { matches, fixedPrice, get, wait: async () => {}, now: () => now, readIndex, state });

  const fromIndex = await search();
  assert.equal(fromIndex.discovery, 'index');
  assert.deepEqual(requested, ['/robots.txt', '/marketcommodity.php?id=301', '/marketcommodity.php?id=303']);
  assert.equal(fromIndex.items.length, 2);

  requested.length = 0;
  now += 30 * 60_000;
  assert.equal((await search()).items.length, 2);
  assert.deepEqual(requested, ['/robots.txt'], 'checks from the last hour are reused');

  requested.length = 0;
  now += 40 * hour;
  const stale = await search();
  assert.equal(stale.discovery, 'pages');
  assert.deepEqual(requested.slice(0, 3), ['/robots.txt', '/marketcommoditylist.php?f=296', '/marketcommoditylist.php?f=296&p=2']);
  assert.equal((await search(() => { throw new Error('ENOENT'); })).discovery, 'pages');

  limited = true;
  now += 2 * hour;
  const blocked = await search(() => ({ ...index, forums: { cpu: { scannedAt: now } } }));
  assert.match(blocked.failureMessage, /HTTP 429/);
  requested.length = 0;
  await assert.rejects(search(), /暫停查詢 30 分鐘/);
  assert.deepEqual(requested, []);
  now += 31 * 60_000;
  limited = false;
  assert.equal((await search(() => ({ ...index, forums: { cpu: { scannedAt: now } } }))).discovery, 'index');
});

test('Mobile01 broad keywords search the whole index together with the computer category pages', async () => {
  const now = Date.parse('2026-12-11T02:00:00Z');
  const requested = [];
  let pagesFail = false;
  const get = async value => {
    const url = new URL(value);
    requested.push(url.pathname + url.search);
    if (url.pathname === '/robots.txt') return { status: 200, data: 'User-agent: *\nDisallow: /marketsearch.php' };
    if (url.pathname === '/marketcommoditylist.php') {
      if (pagesFail) return { status: 500, data: '' };
      return { status: 200, data: mobileList([{ id: 100, name: '自組桌機 i5-12400F 16G' }, { id: 101, name: '自組桌機 i7-12700 32G' }]) };
    }
    return { status: 200, data: mobileDetail() };
  };
  const row = (id, name, forum) => ({ url: `https://www.mobile01.com/marketcommodity.php?id=${id}`, name, forum });
  const index = { version: 1, builtAt: now - 3_600_000,
    forums: { cpu: { scannedAt: now - 3_600_000 }, motherboard: { scannedAt: now - 3_600_000 }, gpu: { scannedAt: now - 50 * 3_600_000 } },
    listings: [row(201, 'Intel i5-13400', 'cpu'), row(202, 'Intel i5-12600K', 'cpu'), row(203, 'B760M + i5-13400 套裝', 'motherboard'),
      row(204, 'Intel i5-14400F', 'cpu'), row(205, 'Intel i5-12400', 'cpu'), row(206, 'Intel i5-11400', 'cpu'), row(207, 'RTX 3060 i5 主機拆下', 'gpu')] };
  const search = () => searchMobile01Catalog('i5', { matches: (item, keyword) => item.name.includes(keyword), fixedPrice, get,
    wait: async () => {}, now: () => now, readIndex: () => index, state: { details: new Map(), cooldownUntil: 0 } });

  const result = await search();
  assert.equal(result.discovery, 'index+pages');
  assert.deepEqual(requested.slice(0, 3), ['/robots.txt', '/marketcommoditylist.php?c=17', '/marketcommoditylist.php?c=17&p=2']);
  // The computer page's match and the index rows alternate; the stale GPU forum is left out; six listings are opened.
  assert.deepEqual(requested.slice(3).map(path => path.split('=')[1]), ['100', '201', '202', '203', '204', '205']);
  assert.equal(result.scanned, 6);

  requested.length = 0;
  pagesFail = true;
  const partial = await search();
  assert.equal(partial.discoveryFailed, 1);
  assert.match(partial.failureMessage, /電腦分類頁讀取失敗/);
  assert.deepEqual(requested.slice(2).map(path => path.split('=')[1]), ['201', '202', '203', '204', '205', '206']);
});
