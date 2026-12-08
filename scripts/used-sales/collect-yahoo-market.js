// Query the public Yahoo auction index with image-catalog keywords and verify each matching detail page.
const fs = require('node:fs');
const path = require('node:path');
const { setTimeout: sleep } = require('node:timers/promises');
const axios = require('axios');
const cheerio = require('cheerio');
const store = require('./db');
const { buildScope, matchScope } = require('./ptt-scope');
const { parseHit, applyItemPage } = require('./parse-yahoo');
const { stripContacts } = require('./parse-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { robotsPolicy } = require('./collect-ptt');

const BASE = 'https://tw.bid.yahoo.com';
const UA = 'NMDWSM-used-parts-collection/1.0 (user-directed reference collection; OpenAI Codex)';
const SOURCE = 'yahoo';
const VERSION = 'yahoo-market-1';
const CUTOFF = Date.parse('2025-01-01T00:00:00+08:00');
const CACHE = path.resolve(__dirname, '../../.cache/used-sales');
const maxRequests = Number(process.argv.find(arg => arg.startsWith('--max-requests='))?.split('=')[1] || 450);

function searchTerms(scope) {
  const terms = new Map();
  function add(term, category) {
    if (term) terms.set(category + ':' + term, { term, category });
  }
  for (const item of scope.items) {
    if (item.category === 'gpu') add(item.group.toUpperCase(), 'gpu');
    else if (item.category === 'motherboard') add(item.canonical.match(/\b[A-Z][0-9]{3}[A-Z]?\b/i)?.[0].toUpperCase(), 'motherboard');
    else if (item.category === 'ram') add((item.group + ' ' + (item.canonical.match(/\b(?:8|16|24|32|48|64|96|128)gb\b/i)?.[0] || '')).trim(), 'ram');
    else add(item.aliases.find(alias => /^\d/.test(alias)), 'cpu');
  }
  return [...terms.values()].sort((a, b) => a.category.localeCompare(b.category) || a.term.localeCompare(b.term));
}

function auctionJson(html) {
  const embedded = cheerio.load(html)('#isoredux-data').text();
  if (!embedded) throw new Error('Yahoo 拍賣頁缺少公開商品欄位');
  return JSON.parse(embedded);
}

async function main() {
  if (!Number.isSafeInteger(maxRequests) || maxRequests < 3) throw new Error('Yahoo 請求額度無效');
  const scope = buildScope();
  const terms = searchTerms(scope);
  const key = fs.readFileSync(path.join(CACHE, 'seller-hmac.key'), 'utf8').trim();
  const db = store.open();
  let runId, requests = 0, lastRequest = 0, policy, reason, saved = 0;
  const startedAt = new Date().toISOString();
  const fetchPublic = async pathname => {
    if (requests >= maxRequests) throw new Error('本批請求額度用完，已儲存進度');
    if (policy && !policy.allowed(pathname)) throw new Error('robots.txt 不允許 ' + pathname);
    const wait = (policy?.delay || 3500) - (Date.now() - lastRequest);
    if (wait > 0) await sleep(wait);
    lastRequest = Date.now();
    requests++;
    const response = await axios.get(BASE + pathname, { headers: { 'User-Agent': UA, 'Accept-Language': 'zh-TW' },
      responseType: 'text', maxRedirects: 0, maxContentLength: 6 * 1024 * 1024, timeout: 20000, validateStatus: () => true });
    if ([404,410].includes(response.status) && /^\/item\/\d+$/.test(pathname)) return null;
    if (response.status !== 200) throw new Error('HTTP ' + response.status + ' ' + pathname);
    if (response.headers['cf-mitigated'] === 'challenge' || /<title>\s*(?:Just a moment|Access Denied)/i.test(response.data)) throw new Error('遇到驗證頁');
    return response.data;
  };
  try {
    await db.exec("PRAGMA busy_timeout=20000; PRAGMA foreign_keys=ON;" +
      "CREATE TABLE IF NOT EXISTS used_yahoo_market_state (id INTEGER PRIMARY KEY CHECK(id=1), scope_sha256 TEXT NOT NULL, term_index INTEGER NOT NULL, page INTEGER NOT NULL);");
    const enabled = await db.get('SELECT enabled FROM used_sources WHERE id=?', [SOURCE]);
    if (!enabled?.enabled) throw new Error('Yahoo 拍賣來源未啟用');
    let state = await db.get('SELECT * FROM used_yahoo_market_state WHERE id=1');
    if (state?.scope_sha256 !== scope.sha256) {
      await db.run('INSERT OR REPLACE INTO used_yahoo_market_state VALUES (1,?,0,1)', [scope.sha256]);
      state = { term_index: 0, page: 1 };
    }
    runId = (await db.run('INSERT INTO used_crawl_runs (source_id,mode,started_at,parser_version) VALUES (?,?,?,?)',
      [SOURCE, 'catalog_incremental', startedAt, VERSION])).lastID;
    const robots = await fetchPublic('/robots.txt');
    policy = robotsPolicy(robots);
    await db.run('UPDATE used_sources SET robots_checked_at=?,robots_sha256=? WHERE id=?', [startedAt, sha256(robots), SOURCE]);
    const seen = new Set();
    let termIndex = state.term_index;
    let page = state.page;
    // The index is updated regularly, with the cursor moving through the catalog each day.
    for (let searched = 0; searched < terms.length; ) {
      const { term, category } = terms[termIndex];
      const query = encodeURIComponent(term + ' 二手');
      const site = auctionJson(await fetchPublic('/search/auction/product?p=' + query + '&pg=' + page));
      const hits = site.search?.ecsearch?.hits;
      if (!Array.isArray(hits)) throw new Error('Yahoo 搜尋結果格式異常');
      let newOnPage = 0;
      for (const hit of hits) {
        const id = String(hit.ec_productid);
        if (!/^\d+$/.test(id) || seen.has(id)) continue;
        seen.add(id);
        newOnPage++;
        if (!(Number(hit.ec_buy_count) > 0)) continue;
        const prior = await db.get('SELECT sale_status FROM used_listings WHERE source_id=? AND source_listing_id=?', [SOURCE, id]);
        if (prior?.sale_status === 'sold') continue;
        const match = matchScope(hit.ec_title || '', scope, category);
        if (match.level !== 'exact_alias') continue;
        const parsed = parseHit(hit, { term, category });
        if (!parsed || parsed.items[0].exclude_reason && !['store_listing_not_marked_used'].includes(parsed.items[0].exclude_reason)) continue;
        if (parsed.posted_at && Date.parse(parsed.posted_at) < CUTOFF) continue;
        const itemPath = '/item/' + id;
        const html = await fetchPublic(itemPath);
        if (html === null) continue;
        const detail = auctionJson(html).item;
        if (!detail || String(detail.id) !== id || String(detail.condition) !== '2' || Number(detail.type) !== 1 || detail.isSnapshot || detail.isBargain) continue;
        applyItemPage(parsed, html);
        if (parsed.sale_status !== 'sold') continue;
        const row = parsed.items[0];
        if (row.exclude_reason === 'store_listing_not_marked_used') row.exclude_reason = null;
        const price = Number(detail.price);
        if (row.needs_review || !Number.isSafeInteger(price) || price <= 0) continue;
        row.last_listed_price = price;
        row.calibration_eligible = 0;
        row.model_text = stripContacts(row.model_text) || match.matches[0].canonical;
        row.evidence_text = stripContacts(row.evidence_text);
        parsed.title = stripContacts(parsed.title) || row.model_text;
        await db.exec('BEGIN IMMEDIATE');
        try {
          await saveParsed(db, { sourceId: SOURCE, parserVersion: VERSION, key, runId, listingId: id, url: BASE + itemPath, html, parsed });
          await db.exec('COMMIT');
        } catch (error) { await db.exec('ROLLBACK'); throw error; }
        saved++;
      }
      if (hits.length >= 40 && newOnPage && page < 3) page++;
      else { termIndex = (termIndex + 1) % terms.length; page = 1; searched++; }
      await db.run('UPDATE used_yahoo_market_state SET term_index=?,page=? WHERE id=1', [termIndex, page]);
    }
  } catch (error) {
    reason = error.message;
    console.error(reason);
  } finally {
    if (runId) await db.run('UPDATE used_crawl_runs SET finished_at=?,status=?,stop_reason=?,requests=?,cursor=? WHERE id=?',
      [new Date().toISOString(), reason ? 'stopped' : 'finished', reason || null, requests,
        JSON.stringify(await db.get('SELECT term_index,page FROM used_yahoo_market_state WHERE id=1')), runId]);
    await db.close();
  }
  console.log(JSON.stringify({ runId, terms: terms.length, requests, saved, reason }));
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
