// Daily index of Mobile01 listings for sale in the four part forums, built from the category tables only. It is a list
// of candidates, not evidence: a search still opens each listing before showing it, and a listing missing from the
// tables is never taken as sold. Kept apart from the sold-price database.
const axios = require('axios');
const { setTimeout: sleep } = require('node:timers/promises');
const { robotsPolicy } = require('../../scripts/used-sales/collect-ptt');
const { ORIGIN, USER_AGENT, CHALLENGE, FORUM, mobile01ListRows } = require('./mobile01-market');

const INDEX_VERSION = 1;
const FORUMS = Object.freeze(Object.fromEntries(Object.entries(FORUM).map(([category, id]) => [category.replace(/^part_/, ''), id])));
const ROWS_PER_PAGE = 12;
const KEEP_UNSEEN_MS = 48 * 3600_000;
const KEEP_UNSCANNED_MS = 72 * 3600_000;

class StopCrawl extends Error {}

async function crawlForums({ get = axios.get, wait = sleep, now = Date.now, maxRequests = 150, delay = 6000, maxPages = 40, log = () => {} } = {}) {
  let requests = 0, pause = delay;
  const options = { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' }, responseType: 'text', timeout: 20000,
    maxRedirects: 0, validateStatus: () => true };
  const fetchPage = async (pathname, policy) => {
    if (requests >= maxRequests) throw new StopCrawl(`已達請求上限 ${maxRequests}`);
    if (policy && !policy.allowed(pathname)) throw new StopCrawl(`robots.txt 禁止讀取 ${pathname}`);
    if (requests) await wait(pause);
    requests += 1;
    let response;
    try { response = await get(ORIGIN + pathname, options); }
    catch (error) { throw new StopCrawl(`網路錯誤（${pathname}）：${error.message}`); }
    const html = String(response.data ?? '');
    if ([401, 403, 429].includes(response.status) || response.status >= 500 || response.headers?.['cf-mitigated'] === 'challenge' ||
        CHALLENGE.test(html) || /login\.php|captcha/i.test(response.headers?.location || '')) {
      throw new StopCrawl(`Mobile01 存取受限（HTTP ${response.status}，${pathname}）`);
    }
    if (response.status !== 200) throw new StopCrawl(`Mobile01 回應 HTTP ${response.status}（${pathname}）`);
    return html;
  };
  const scans = {};
  let stopReason = null;
  try {
    let policy;
    try { policy = robotsPolicy(await fetchPage('/robots.txt')); }
    catch (error) { throw error instanceof StopCrawl ? error : new StopCrawl(`robots.txt 無法確認：${error.message}`); }
    pause = Math.max(delay, policy.delay);
    for (const [name, forum] of Object.entries(FORUMS)) {
      const scan = scans[name] = { forum, pages: 0, complete: false, rows: [], excluded: { exchange: 0, auction: 0 } };
      const seen = new Set();
      for (let page = 1; page <= maxPages; page += 1) {
        const html = await fetchPage(`/marketcommoditylist.php?f=${forum}${page > 1 ? `&p=${page}` : ''}`, policy);
        const rows = mobile01ListRows(html);
        const fresh = rows.filter(row => !seen.has(row.url));
        scan.pages = page;
        for (const row of fresh) {
          seen.add(row.url);
          if (row.exchange) scan.excluded.exchange += 1;
          else if (row.mode === '競標') scan.excluded.auction += 1;
          else scan.rows.push({ ...row, forum: name, page });
        }
        log(`${name} 第 ${page} 頁：${rows.length} 筆，新 ${fresh.length} 筆，請求 ${requests}`);
        // The last page holds fewer than a full page; a page that repeats earlier rows means the pager ran out.
        if (rows.length < ROWS_PER_PAGE || !fresh.length) { scan.complete = true; break; }
      }
    }
  } catch (error) {
    if (!(error instanceof StopCrawl) && !/Mobile01 公開分類格式無法驗證/.test(error.message)) throw error;
    stopReason = error.message;
  }
  return { scans, requests, stopReason, finishedAt: now() };
}

// A complete forum scan replaces that forum's rows; rows missing from it stay for two days so a listing that briefly
// drops off the table is not lost. A forum that could not be scanned keeps its previous rows for three days.
function mergeIndex(previous, { scans, requests, stopReason, finishedAt }) {
  const now = finishedAt;
  const before = new Map((previous?.version === INDEX_VERSION ? previous.listings : []).map(row => [row.url, row]));
  const listings = [], forums = {};
  for (const [name, forum] of Object.entries(FORUMS)) {
    const scan = scans[name];
    const previousRows = [...before.values()].filter(row => row.forum === name);
    const scanned = new Map((scan?.rows || []).map(row => [row.url, {
      url: row.url, name: row.name, forum: name, price: row.price, delistDate: row.delistDate, page: row.page,
      firstSeenAt: before.get(row.url)?.firstSeenAt ?? now, lastSeenAt: now
    }]));
    const keepFor = scan?.complete ? KEEP_UNSEEN_MS : KEEP_UNSCANNED_MS;
    const kept = previousRows.filter(row => !scanned.has(row.url) && now - row.lastSeenAt < keepFor);
    listings.push(...scanned.values(), ...kept);
    forums[name] = {
      forum, complete: Boolean(scan?.complete), pages: scan?.pages ?? 0, listings: scanned.size + kept.length,
      scannedAt: scan?.complete ? now : previous?.forums?.[name]?.scannedAt ?? null, excluded: scan?.excluded ?? null
    };
  }
  return { version: INDEX_VERSION, builtAt: now, complete: Object.values(forums).every(forum => forum.complete),
    requests, stopReason, forums, listings };
}

module.exports = { INDEX_VERSION, FORUMS, crawlForums, mergeIndex };
