// Collect Mobile01 小惡魔市集 電腦 > 核心組件 listings (CPU, motherboard, RAM, GPU) into data/used-sales.db.
// Same rules as the Coolaler collector: robots.txt honoured (Mobile01 allows Claude-User on these pages and declares
// ai-input=yes, ai-train=no), one request at a time, honest User-Agent, stop on login/challenge/403/429.
// These are live listings: a listing seen once is 'for_sale' at that time; later absence is never taken as sold.
//   node scripts/used-sales/collect-mobile01.js [--max-pages=60] [--max-requests=1800] [--delay=6000]
const axios = require('axios');
const cheerio = require('cheerio');
const fs = require('fs');
const path = require('path');
const store = require('./db');
const { robotsAllows, hmacKey } = require('./collect-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { PARSER_VERSION, parseCommodity } = require('./parse-mobile01');

const BASE = 'https://www.mobile01.com';
const LIST = '/marketcommoditylist.php?c=17&s=5'; // 電腦 > 核心組件
const USER_AGENT = 'NMDWSM-used-parts-research/0.1 (personal used hardware price study)';
const RAW = path.join(__dirname, '..', '..', '.cache', 'used-sales', 'raw', 'mobile01');

const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const MAX_PAGES = Number(args['max-pages'] || 60);
const MAX_REQUESTS = Number(args['max-requests'] || 1800);
const DELAY = Math.max(5000, Number(args.delay || 6000));
const RECHECK_HOURS = Number(args['recheck-hours'] || 24);

class StopRun extends Error {}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

async function main() {
  const db = await store.init();
  const source = await db.get("SELECT enabled, disabled_reason FROM used_sources WHERE id = 'mobile01'");
  if (!source?.enabled) {
    console.log(source?.disabled_reason || 'Mobile01 source disabled');
    await db.close();
    return;
  }
  const key = hmacKey();
  let requests = 0, robots = null, runId = null;

  const fetchPage = async pathname => {
    if (requests >= MAX_REQUESTS) throw new StopRun(`request budget ${MAX_REQUESTS} reached`);
    if (robots !== null && !robotsAllows(robots, pathname)) throw new StopRun(`robots.txt disallows ${pathname}`);
    if (requests > 0) await sleep(DELAY);
    requests += 1;
    if (runId) await db.run('UPDATE used_crawl_runs SET requests = ? WHERE id = ?', [requests, runId]);
    let response;
    try {
      response = await axios.get(BASE + pathname, { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
        responseType: 'text', timeout: 20000, maxRedirects: 2, validateStatus: () => true });
    } catch (error) {
      throw new StopRun(`network error on ${pathname}: ${error.message}`);
    }
    if ([401, 403, 429].includes(response.status) || response.status >= 500) throw new StopRun(`HTTP ${response.status} on ${pathname}`);
    const html = String(response.data);
    if (/cf-challenge|challenge-platform|Just a moment|captcha/i.test(html)) throw new StopRun(`challenge page on ${pathname}`);
    if (/login\.php/.test(response.request?.path || '')) throw new StopRun(`redirected to login on ${pathname}`);
    return response.status === 200 ? html : null;
  };

  await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('mobile01', 'Mobile01 小惡魔市集 電腦核心組件', ?)`, [BASE]);
  robots = await fetchPage('/robots.txt') || '';
  if (!robotsAllows(robots, LIST) || !robotsAllows(robots, '/marketcommodity.php?id=1')) throw new Error('robots.txt no longer allows the market pages');
  await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?', [new Date().toISOString(), sha256(robots), 'mobile01']);
  runId = (await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, requests) VALUES ('mobile01', ?, ?, ?, ?)`,
    [args.mode || 'trial', new Date().toISOString(), PARSER_VERSION, requests])).lastID;

  let stopReason = null, seen = 0, saved = 0;
  try {
    for (let page = 1; page <= MAX_PAGES; page += 1) {
      const html = await fetchPage(page === 1 ? LIST : `${LIST}&p=${page}`);
      if (!html) break;
      const $ = cheerio.load(html);
      const rows = new Map();
      $('a[href*="marketcommodity.php?id="]').each((_, node) => {
        const href = $(node).attr('href');
        const id = (href.match(/id=(\d+)/) || [])[1];
        const text = $(node).text().replace(/\s+/g, ' ').trim().replace(/\s*\d+人詢問中.*$/, '');
        if (id && text && !rows.has(id)) rows.set(id, { href: `/marketcommodity.php?id=${id}`, title: text });
      });
      if (!rows.size) break;
      for (const [id, row] of rows) {
        seen += 1;
        const known = await db.get(`SELECT last_observed_at FROM used_listings WHERE source_id = 'mobile01' AND source_listing_id = ?`, [id]);
        if (known && Date.now() - Date.parse(known.last_observed_at) < RECHECK_HOURS * 3600e3) continue;
        const item = await fetchPage(row.href);
        if (!item) continue;
        let parsed, error;
        try { parsed = parseCommodity(item, { url: BASE + row.href, listTitle: row.title }); } catch (caught) { error = caught; }
        if (!await saveParsed(db, { sourceId: 'mobile01', parserVersion: PARSER_VERSION, key, runId, listingId: id, url: BASE + row.href, html: item, parsed, error })) continue;
        fs.mkdirSync(RAW, { recursive: true });
        fs.writeFileSync(path.join(RAW, `${id}.html`), item);
        fs.writeFileSync(path.join(RAW, `${id}.json`), JSON.stringify({ url: BASE + row.href, listTitle: row.title, fetchedAt: new Date().toISOString() }));
        saved += 1;
      }
      await db.run('UPDATE used_crawl_runs SET cursor = ? WHERE id = ?', [JSON.stringify({ page: page + 1 }), runId]);
    }
  } catch (error) {
    if (!(error instanceof StopRun)) throw error;
    stopReason = error.message;
  } finally {
    await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ? WHERE id = ?',
      [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, requests, runId]);
  }
  console.log(JSON.stringify({ runId, requests, seen, saved, stopReason }));
  await db.close();
}

main().catch(error => { console.error(error); process.exitCode = 1; });
