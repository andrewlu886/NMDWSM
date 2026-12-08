// Collect PCDVD 二手貨市場 threads: 電腦核心零組件 (f=35) and 電腦顯示設備 (f=37, graphics cards are listed there
// too) into data/used-sales.db. robots.txt allows everything for '*' and names no AI agents; same polite rules as
// the other collectors (one request at a time, honest User-Agent, stop on login/challenge/403/429/5xx).
//   node scripts/used-sales/collect-pcdvd.js --since=2025-01-01 [--max-requests=3000] [--delay=6000]
const axios = require('axios');
const cheerio = require('cheerio');
const fs = require('fs');
const path = require('path');
const store = require('./db');
const { robotsAllows, hmacKey } = require('./collect-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { PARSER_VERSION, parseThread, decode } = require('./parse-pcdvd');

const BASE = 'https://www.pcdvd.com.tw/';
const FORUMS = [{ id: 35, name: '電腦核心零組件' }, { id: 37, name: '電腦顯示設備' }];
const USER_AGENT = 'NMDWSM-used-parts-research/0.1 (personal used hardware price study)';
const RAW = path.join(__dirname, '..', '..', '.cache', 'used-sales', 'raw', 'pcdvd');

const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const SINCE = args.since || '2025-01-01';
const MAX_REQUESTS = Number(args['max-requests'] || 3000);
const DELAY = Math.max(5000, Number(args.delay || 6000));
const RECHECK = 'recheck' in args;
// Resume point after a pause: --forums=37 --start-page=22 skips boards and list pages already walked.
const ONLY_FORUMS = args.forums ? args.forums.split(',').map(Number) : null;
const START_PAGE = Number(args['start-page'] || 1);

class StopRun extends Error {}
// A page that still answers 502/503/504 after the retries: skipped and listed, not fatal on its own.
class GatewayError extends Error {}
const MAX_GATEWAY_STREAK = 5;
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
// Sale-looking titles only; want-to-buy and exchange threads are skipped before any thread request.
const SALE_TITLE = /售|賣|出清|讓|\$|元/;
const NOT_SALE_TITLE = /徵|收購|求購|換\s*[\]】]|交換/;

async function main() {
  const db = await store.init();
  const key = hmacKey();
  let requests = 0, robots = null, runId = null;

  const fetchPage = async pathname => {
    if (requests >= MAX_REQUESTS) throw new StopRun(`request budget ${MAX_REQUESTS} reached`);
    if (robots !== null && !robotsAllows(robots, `/${pathname}`)) throw new StopRun(`robots.txt disallows ${pathname}`);
    if (requests > 0) await sleep(DELAY);
    requests += 1;
    if (runId) await db.run('UPDATE used_crawl_runs SET requests = ? WHERE id = ?', [requests, runId]);
    let response;
    // PCDVD's origin intermittently answers 502 through Cloudflare. A gateway error gets two slow retries
    // (1 and 2 minutes); 401/403/429 and repeated gateway errors stop the run.
    for (let attempt = 0; ; attempt += 1) {
      try {
        response = await axios.get(BASE + pathname, { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
          responseType: 'arraybuffer', timeout: 25000, maxRedirects: 2, validateStatus: () => true });
      } catch (error) {
        // A dropped connection is treated like a gateway error: one slow retry, then this page is skipped.
        if (attempt >= 1) throw new GatewayError(`network error on ${pathname}: ${error.message}`);
        await sleep(60000);
        continue;
      }
      if (![502, 503, 504].includes(response.status) || attempt === 2) break;
      await sleep(60000 * (attempt + 1));
    }
    if ([401, 403, 429].includes(response.status)) throw new StopRun(`HTTP ${response.status} on ${pathname}`);
    if (response.status >= 500) throw new GatewayError(`HTTP ${response.status} on ${pathname}`);
    const html = pathname === 'robots.txt' ? Buffer.from(response.data).toString('utf8') : decode(response.data);
    if (/cf-challenge|challenge-platform|Just a moment/i.test(html)) throw new StopRun(`challenge page on ${pathname}`);
    if (/您沒有登入|您沒有權限|未登入或者您沒有權限/.test(html)) throw new StopRun(`login wall on ${pathname}`);
    return response.status === 200 ? html : null;
  };

  await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('pcdvd', 'PCDVD 二手貨市場', ?)`, [BASE]);
  robots = await fetchPage('robots.txt') || '';
  await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?', [new Date().toISOString(), sha256(robots), 'pcdvd']);
  runId = (await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, requests) VALUES ('pcdvd', ?, ?, ?, ?)`,
    [args.mode || 'trial', new Date().toISOString(), PARSER_VERSION, requests])).lastID;

  let stopReason = null, seen = 0, saved = 0, skipped = 0, streak = 0;
  const failedPages = [];
  // Runs a fetch; a gateway error is recorded and returns null until MAX_GATEWAY_STREAK of them happen in a row.
  const tolerant = async pathname => {
    try {
      const html = await fetchPage(pathname);
      streak = 0;
      return html;
    } catch (error) {
      if (!(error instanceof GatewayError)) throw error;
      failedPages.push(pathname);
      if (++streak >= MAX_GATEWAY_STREAK) throw new StopRun(`${streak} gateway errors in a row, last on ${pathname}`);
      return null;
    }
  };
  try {
    for (const forum of FORUMS.filter(entry => !ONLY_FORUMS || ONLY_FORUMS.includes(entry.id))) {
      for (let page = ONLY_FORUMS ? START_PAGE : 1; ; page += 1) {
        // The same list URLs the forum itself links to (newest last post first).
        const html = await tolerant(page === 1 ? `forumdisplay.php?f=${forum.id}`
          : `forumdisplay.php?f=${forum.id}&page=${page}&sort=lastpost&order=&pp=18&daysprune=-1`);
        if (!html) { if (failedPages[failedPages.length - 1]?.includes(`f=${forum.id}`)) continue; break; }
        const $ = cheerio.load(html);
        const rows = [];
        $('a[href^="showthread.php?"]').each((_, node) => {
          const href = $(node).attr('href') || '';
          const id = (href.match(/[?&]t=(\d+)/) || [])[1];
          const title = $(node).text().trim();
          if (!id || !title || /goto=/.test(href) || rows.some(row => row.id === id)) return;
          // Last post date sits in the same table row: '2026-11-30 ... 10:12 PM'.
          const lastPost = ($(node).closest('tr').text().match(/(20\d{2}-\d{2}-\d{2})/g) || []).pop() || null;
          rows.push({ id, title, lastPost });
        });
        if (!rows.length) break;
        for (const row of rows) {
          seen += 1;
          if (!SALE_TITLE.test(row.title) || NOT_SALE_TITLE.test(row.title)) { skipped += 1; continue; }
          const known = await db.get(`SELECT sale_status, posted_at FROM used_listings WHERE source_id = 'pcdvd' AND source_listing_id = ?`, [row.id]);
          // Backfill only adds threads not seen yet; re-reading open listings is left to a --recheck run.
          if (known && (!RECHECK || ['sold', 'withdrawn'].includes(known.sale_status) || (known.posted_at || '').slice(0, 10) < SINCE)) continue;
          const thread = await tolerant(`showthread.php?t=${row.id}`);
          if (!thread) continue;
          let parsed, error;
          try { parsed = parseThread(thread, { url: `${BASE}showthread.php?t=${row.id}`, forumName: forum.name }); } catch (caught) { error = caught; }
          // Lists are by last post, so an old thread can surface with a new reply: keep only threads started since SINCE.
          if (!parsed || (parsed.posted_at || '').slice(0, 10) < SINCE) continue;
          if (!await saveParsed(db, { sourceId: 'pcdvd', parserVersion: PARSER_VERSION, key, runId, listingId: row.id, url: `${BASE}showthread.php?t=${row.id}`, html: thread, parsed, error })) continue;
          fs.mkdirSync(RAW, { recursive: true });
          fs.writeFileSync(path.join(RAW, `${row.id}.html`), thread);
          fs.writeFileSync(path.join(RAW, `${row.id}.json`), JSON.stringify({ url: `${BASE}showthread.php?t=${row.id}`, forum: forum.name, fetchedAt: new Date().toISOString() }));
          saved += 1;
        }
        await db.run('UPDATE used_crawl_runs SET cursor = ? WHERE id = ?', [JSON.stringify({ forum: forum.id, page: page + 1 }), runId]);
        // Once a whole page's last posts are older than SINCE, every later page is older too.
        if (rows.every(row => row.lastPost && row.lastPost < SINCE)) break;
      }
    }
  } catch (error) {
    if (!(error instanceof StopRun)) throw error;
    stopReason = error.message;
  } finally {
    await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ?, cursor = ? WHERE id = ?',
      [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, requests, JSON.stringify({ failedPages }), runId]);
  }
  console.log(JSON.stringify({ runId, requests, seen, saved, skipped, failedPages: failedPages.length, stopReason }));
  await db.close();
}

main().catch(error => { console.error(error); process.exitCode = 1; });
