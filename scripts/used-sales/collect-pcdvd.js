// Collect PCDVD 二手貨市場 threads: 電腦核心零組件 (f=35) and 電腦顯示設備 (f=37, graphics cards are listed there
// too) into data/used-sales.db. robots.txt allows everything for '*' and names no AI agents; same polite rules as
// the other collectors (one request at a time, honest User-Agent, bounded backoff for temporary outages).
//   node scripts/used-sales/collect-pcdvd.js --since=2025-01-01 [--max-requests=3000] [--delay=6000]
const axios = require('axios');
const cheerio = require('cheerio');
const path = require('path');
const store = require('./db');
const { robotsAllows, hmacKey, storeForumListing } = require('./collect-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { PARSER_VERSION, parseThread, decode } = require('./parse-pcdvd');

const { CrawlStop, createCrawlRequest, getForumCursor, keepAliveAgent } = require('./crawl-request');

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

// Sale-looking titles only; want-to-buy and exchange threads are skipped before any thread request.
const SALE_TITLE = /售|賣|出清|讓|\$|元/;
const NOT_SALE_TITLE = /徵|收購|求購|換\s*[\]】]|交換/;

async function main() {
  const db = await store.init({ busyTimeout: 20_000 });
  const mode = args.mode || 'trial';
  const scope = JSON.stringify([SINCE, ONLY_FORUMS, START_PAGE, RECHECK]);
  let runId, requester, robots, cursor;
  let stopReason = null, seen = 0, saved = 0, skipped = 0;
  try {
    const key = hmacKey();
    await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('pcdvd', 'PCDVD 二手貨市場', ?)`, [BASE]);
    cursor = await getForumCursor(db, 'pcdvd', mode, scope);
    runId = (await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, cursor)
      VALUES ('pcdvd', ?, ?, ?, ?)`, [mode, new Date().toISOString(), PARSER_VERSION, JSON.stringify(cursor)])).lastID;
    // Slow replies get 40 s before they count as a failure; one connection is reused across pages.
    const agent = keepAliveAgent();
    requester = await createCrawlRequest({ db, source: 'pcdvd', maxRequests: MAX_REQUESTS, delay: DELAY,
      request: pathname => axios.get(BASE + pathname, { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
        responseType: 'arraybuffer', timeout: 40000, httpsAgent: agent, maxRedirects: 2, validateStatus: () => true }),
      decode: (response, pathname) => pathname === 'robots.txt' ? Buffer.from(response.data).toString('utf8') : decode(response.data) });
    const fetchPage = pathname => requester.fetch(pathname, {
      allowed: name => robots === undefined || robotsAllows(robots, `/${name}`), missing: [404, 410],
      onRequest: requests => db.run('UPDATE used_crawl_runs SET requests=? WHERE id=?', [requests, runId])
    });
    const checkpoint = async value => {
      cursor = { scope, ...value };
      await db.run('UPDATE used_crawl_runs SET cursor=? WHERE id=?', [JSON.stringify(cursor), runId]);
    };
    robots = await fetchPage('robots.txt') || '';
    await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?',
      [new Date().toISOString(), sha256(robots), 'pcdvd']);

    const forums = FORUMS.filter(entry => !ONLY_FORUMS || ONLY_FORUMS.includes(entry.id));
    const resumeAt = forums.findIndex(forum => forum.id === cursor?.forum);
    const firstPage = ONLY_FORUMS ? START_PAGE : 1;
    const resumePage = resumeAt >= 0 ? cursor.page : firstPage;
    for (const [index, forum] of forums.entries()) {
      if (index < resumeAt) continue;
      for (let page = index === resumeAt ? resumePage : firstPage; ; page += 1) {
        await checkpoint({ forum: forum.id, page });
        const html = await fetchPage(page === 1 ? `forumdisplay.php?f=${forum.id}`
          : `forumdisplay.php?f=${forum.id}&page=${page}&sort=lastpost&order=&pp=18&daysprune=-1`);
        if (!html) break;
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
          const thread = await fetchPage(`showthread.php?t=${row.id}`);
          if (!thread) continue;
          let parsed, error;
          try { parsed = parseThread(thread, { url: `${BASE}showthread.php?t=${row.id}`, forumName: forum.name }); } catch (caught) { error = caught; }
          // Lists are by last post, so an old thread can surface with a new reply: keep only threads started since SINCE.
          if (!parsed || (parsed.posted_at || '').slice(0, 10) < SINCE) continue;
          const url = `${BASE}showthread.php?t=${row.id}`;
          if (await storeForumListing(db, RAW, { id: row.id, url, forum: forum.name, html: thread },
            () => saveParsed(db, { sourceId: 'pcdvd', parserVersion: PARSER_VERSION, key, runId, listingId: row.id, url, html: thread, parsed, error }))) saved += 1;
        }
        // Once a whole page's last posts are older than SINCE, every later page is older too.
        if (rows.every(row => row.lastPost && row.lastPost < SINCE)) break;
      }
    }
    await checkpoint({ done: true });
  } catch (error) {
    stopReason = error.message || error.code || error.name;
    if (!(error instanceof CrawlStop)) throw error;
  } finally {
    try {
      if (runId) await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ? WHERE id = ?',
        [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, requester?.requests ?? 0, runId]);
    } finally { await db.close(); }
  }
  console.log(JSON.stringify({ runId, requests: requester?.requests ?? 0, seen, saved, skipped, stopReason, cursor }));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
