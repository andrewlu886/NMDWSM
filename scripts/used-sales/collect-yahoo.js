// Collect Yahoo拍賣 listings for CPUs, GPUs, RAM and motherboards into data/used-sales.db. robots.txt allows the
// search and item pages and names no AI agents. One search page per query (40 hits carry price, buy count, start
// time, location and description); an item page is read only for listings with platform orders, to get the
// condition (new / used) and the sold quantity. Same polite rules as the other collectors.
//   node scripts/used-sales/collect-yahoo.js [--max-requests=1500] [--delay=6000] [--pages=1]
const axios = require('axios');
const cheerio = require('cheerio');
const fs = require('fs');
const path = require('path');
const sqlite3 = require('sqlite3');
const store = require('./db');
const { robotsAllows, hmacKey } = require('./collect-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { PARSER_VERSION, parseHit, applyItemPage } = require('./parse-yahoo');

const BASE = 'https://tw.bid.yahoo.com';
const USER_AGENT = 'NMDWSM-used-parts-research/0.1 (personal used hardware price study)';
const RAW = path.join(__dirname, '..', '..', '.cache', 'used-sales', 'raw', 'yahoo');
const CATALOG = path.join(__dirname, '..', '..', 'public', 'nmdwsm.db');

const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const MAX_REQUESTS = Number(args['max-requests'] || 1500);
const DELAY = Math.max(5000, Number(args.delay || 6000));
const PAGES = Number(args.pages || 1);

class StopRun extends Error {}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

// Search terms from the site's own model catalog (opened read-only): CPU models, GPU chips, motherboard chipsets,
// plus generic RAM sizes. Product-level names (one specific card SKU) are too narrow for a marketplace search.
function searchTerms() {
  return new Promise((resolve, reject) => {
    const catalog = new sqlite3.Database(`file:${CATALOG}?mode=ro`, sqlite3.OPEN_READONLY | sqlite3.OPEN_URI, error => error && reject(error));
    catalog.all('SELECT category, canonical_model, series FROM hardware_models', (error, rows) => {
      catalog.close();
      if (error) return reject(error);
      const terms = new Map();
      for (const row of rows) {
        if (row.category === 'cpu') terms.set(row.canonical_model.replace(/^(?:Intel|AMD)\s+/i, ''), 'cpu');
        if (row.category === 'gpu' && row.series !== 'GPU') terms.set(`${row.canonical_model} 顯示卡`, 'gpu');
        if (row.category === 'motherboard' && row.series === '晶片組估價基準') terms.set(`${row.canonical_model.split(' ').pop()} 主機板`, 'motherboard');
      }
      for (const ram of ['DDR4 8GB', 'DDR4 16GB', 'DDR4 32GB', 'DDR4 16GBx2', 'DDR5 16GB', 'DDR5 32GB', 'DDR5 16GBx2', 'DDR5 32GBx2', 'DDR3 8GB'])
        terms.set(`${ram} 記憶體`, 'ram');
      resolve([...terms].map(([term, category]) => ({ term, category })));
    });
  });
}

async function main() {
  const db = await store.init();
  const key = hmacKey();
  let requests = 0, robots = null, runId = null;

  const fetchPage = async pathname => {
    if (requests >= MAX_REQUESTS) throw new StopRun(`request budget ${MAX_REQUESTS} reached`);
    if (robots !== null && !robotsAllows(robots, pathname)) throw new StopRun(`robots.txt disallows ${pathname}`);
    if (requests > 0) await sleep(DELAY);
    requests += 1;
    if (runId) await db.run('UPDATE used_crawl_runs SET requests = ? WHERE id = ?', [requests, runId]);
    let response;
    // Yahoo's TLS endpoint drops an occasional handshake; one slow retry, then the run stops.
    for (let attempt = 0; ; attempt += 1) {
      try {
        response = await axios.get(BASE + pathname, { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
          responseType: 'text', timeout: 25000, maxRedirects: 2, validateStatus: () => true });
        break;
      } catch (error) {
        if (attempt >= 1) throw new StopRun(`network error on ${pathname}: ${error.message}`);
        await sleep(30000);
      }
    }
    if ([401, 403, 429].includes(response.status) || response.status >= 500) throw new StopRun(`HTTP ${response.status} on ${pathname}`);
    const html = String(response.data);
    if (/captcha|Access Denied|challenge-platform/i.test(html)) throw new StopRun(`challenge page on ${pathname}`);
    return response.status === 200 ? html : null;
  };

  await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('yahoo', 'Yahoo拍賣', ?)`, [BASE]);
  robots = await fetchPage('/robots.txt') || '';
  await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?', [new Date().toISOString(), sha256(robots), 'yahoo']);
  runId = (await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, requests) VALUES ('yahoo', ?, ?, ?, ?)`,
    [args.mode || 'trial', new Date().toISOString(), PARSER_VERSION, requests])).lastID;

  const terms = await searchTerms();
  const start = Number(args['start-term'] || 0);
  let stopReason = null, hitsSeen = 0, saved = 0, itemPages = 0;
  try {
    for (let index = start; index < terms.length; index += 1) {
      const { term, category } = terms[index];
      for (let page = 1; page <= PAGES; page += 1) {
        // '二手' narrows the marketplace to used goods; the term itself still has to appear in each title.
        const html = await fetchPage(`/search/auction/product?p=${encodeURIComponent(`${term} 二手`)}&pg=${page}`);
        if (!html) break;
        let hits = [];
        try { hits = JSON.parse(cheerio.load(html)('#isoredux-data').text()).search?.ecsearch?.hits || []; } catch (_) { hits = []; }
        for (const hit of hits) {
          hitsSeen += 1;
          if (!(Number(hit.ec_buy_count) > 0)) continue;
          const parsed = parseHit(hit, { term, category });
          if (!parsed) continue;
          const id = String(hit.ec_productid);
          const url = `${BASE}/item/${id}`;
          const pageHtml = await fetchPage(`/item/${id}`);
          if (!pageHtml) continue;
          itemPages += 1;
          applyItemPage(parsed, pageHtml);
          if (parsed.items[0].condition_text !== 'used') continue;
          if (!await saveParsed(db, { sourceId: 'yahoo', parserVersion: PARSER_VERSION, key, runId, listingId: id, url, html: pageHtml, parsed })) continue;
          fs.mkdirSync(RAW, { recursive: true });
          fs.writeFileSync(path.join(RAW, `${id}.item.html`), pageHtml);
          fs.writeFileSync(path.join(RAW, `${id}.json`), JSON.stringify({ url, term, category, hit, fetchedAt: new Date().toISOString() }));
          saved += 1;
        }
        if (hits.length < 40) break;
      }
      await db.run('UPDATE used_crawl_runs SET cursor = ? WHERE id = ?', [JSON.stringify({ term: index + 1, of: terms.length }), runId]);
    }
  } catch (error) {
    if (!(error instanceof StopRun)) throw error;
    stopReason = error.message;
  } finally {
    await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ? WHERE id = ?',
      [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, requests, runId]);
  }
  console.log(JSON.stringify({ runId, requests, terms: terms.length, hitsSeen, saved, itemPages, stopReason }));
  await db.close();
}

main().catch(error => { console.error(error); process.exitCode = 1; });
