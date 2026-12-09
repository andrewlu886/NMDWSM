// Collect Coolaler (滄者極限) used-sale threads for CPU, GPU, RAM and motherboards into data/used-sales.db.
// Polite by construction: robots.txt is read and honoured first, one request at a time with a fixed delay, an
// honest User-Agent, and bounded backoff for temporary network and HTTP errors.
//   node scripts/used-sales/collect-coolaler.js --since=2025-01-01 [--max-requests=400] [--delay=5000]
const axios = require('axios');
const cheerio = require('cheerio');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const store = require('./db');
const { PARSER_VERSION, parseThread } = require('./parse-coolaler');
const { saveParsed, sha256 } = require('./store-listing');
const { CrawlStop, createCrawlRequest, getForumCursor, keepAliveAgent } = require('./crawl-request');

const BASE = 'https://www.coolaler.com';
const ROOT_FORUM = '/forums/forums/er-shou-wu-pin-fan-mai.105/';
const TARGET_FORUMS = ['INTEL CPU', 'AMD CPU', 'INTEL 主機板', 'AMD 主機板', '記憶體', 'NVIDIA 顯示卡', 'AMD 顯示卡', '套裝搭售'];
const USER_AGENT = 'NMDWSM-used-parts-research/0.1 (personal used hardware price study)';
const CACHE = path.join(__dirname, '..', '..', '.cache', 'used-sales');
const RAW = path.join(CACHE, 'raw', 'coolaler');

const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const SINCE = args.since || '2025-01-01';
const MAX_REQUESTS = Number(args['max-requests'] || 400);
const DELAY = Math.max(5000, Number(args.delay || 5000));

function hmacKey() {
  const file = path.join(CACHE, 'seller-hmac.key');
  fs.mkdirSync(CACHE, { recursive: true });
  if (!fs.existsSync(file)) fs.writeFileSync(file, crypto.randomBytes(32).toString('hex'));
  return fs.readFileSync(file, 'utf8').trim();
}

function robotsAllows(robots, pathname) {
  // Rules for '*' plus any group naming Claude agents; the most specific (longest) matching rule wins.
  const groups = robots.split(/\n(?=\s*user-agent)/i);
  const relevant = groups.filter(group => /user-agent:\s*(\*|claude|anthropic)/i.test(group));
  const rules = relevant.flatMap(group => [...group.matchAll(/^\s*(allow|disallow):\s*(\S*)/gim)]
    .map(match => ({ allow: match[1].toLowerCase() === 'allow', prefix: match[2] })).filter(rule => rule.prefix));
  if (relevant.some(group => /user-agent:\s*(claude|anthropic)/i.test(group) && /disallow:\s*\/\s*$/im.test(group))) return false;
  const hit = rules.filter(rule => pathname.startsWith(rule.prefix)).sort((a, b) => b.prefix.length - a.prefix.length)[0];
  return !hit || hit.allow;
}

async function main() {
  const db = await store.init({ busyTimeout: 20_000 });
  const mode = args.mode || 'trial';
  const scope = `forum-v1:${SINCE}`;
  let runId, requester, robots, cursor;
  let stopReason = null, threadsSeen = 0, threadsSaved = 0;
  try {
    const key = hmacKey();
    await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('coolaler', '滄者極限 二手物品販賣', ?)`, [BASE]);
    cursor = await getForumCursor(db, 'coolaler', mode, scope);
    runId = (await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, cursor)
      VALUES ('coolaler', ?, ?, ?, ?)`, [mode, new Date().toISOString(), PARSER_VERSION, JSON.stringify(cursor)])).lastID;
    // Slow replies get 40 s before they count as a failure; one connection is reused across pages.
    const agent = keepAliveAgent();
    requester = await createCrawlRequest({ db, source: 'coolaler', maxRequests: MAX_REQUESTS, delay: DELAY,
      request: pathname => axios.get(BASE + pathname, { headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
        responseType: 'text', timeout: 40000, httpsAgent: agent, maxRedirects: 2, validateStatus: () => true }) });
    const fetchPage = pathname => requester.fetch(pathname, {
      allowed: name => robots === undefined || robotsAllows(robots, name), missing: [404, 410],
      onRequest: requests => db.run('UPDATE used_crawl_runs SET requests=? WHERE id=?', [requests, runId])
    });
    const checkpoint = async value => {
      cursor = { scope, ...value };
      await db.run('UPDATE used_crawl_runs SET cursor=? WHERE id=?', [JSON.stringify(cursor), runId]);
    };
    robots = await fetchPage('/robots.txt') || '';
    await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?',
      [new Date().toISOString(), sha256(robots), 'coolaler']);

    // Walk the category forums down to leaf forums that carry thread lists.
    const leaves = [];
    const walk = async (pathname, category, depth) => {
      const html = await fetchPage(pathname);
      if (!html) return;
      const $ = cheerio.load(html);
      const children = $('.node--forum .node-title a').map((_, node) => ({ name: $(node).text().trim(), href: $(node).attr('href') })).get();
      if ($('.structItem--thread').length || !children.length) leaves.push({ pathname, category, html });
      if (depth < 2) for (const child of children) {
        if (depth === 0 && !TARGET_FORUMS.includes(child.name)) continue;
        await walk(child.href, depth === 0 ? child.name : category, depth + 1);
      }
    };
    await walk(ROOT_FORUM, null, 0);

    const resumeAt = leaves.findIndex(leaf => leaf.pathname === cursor?.leaf);
    const resumePage = resumeAt >= 0 ? cursor.page : 1;
    for (const [index, leaf] of leaves.entries()) {
      if (index < resumeAt) continue;
      for (let page = index === resumeAt ? resumePage : 1; ; page += 1) {
        await checkpoint({ leaf: leaf.pathname, page });
        const html = page === 1 ? leaf.html : await fetchPage(`${leaf.pathname}page-${page}`);
        if (!html) break;
        const $ = cheerio.load(html);
        const threads = $('.structItem--thread').map((_, node) => {
          const item = $(node);
          const times = item.find('time').map((__, time) => $(time).attr('datetime')).get();
          return { href: item.find('.structItem-title a[href*="/threads/"]').last().attr('href'), started: times[0], last: times[times.length - 1] };
        }).get().filter(thread => thread.href);
        if (!threads.length) break;
        for (const thread of threads) {
          if (thread.started && thread.started.slice(0, 10) < SINCE) continue;
          const id = (thread.href.match(/\.(\d+)\/?$/) || [])[1];
          if (!id) continue;
          threadsSeen += 1;
          const known = await db.get(`SELECT id, sale_status, last_observed_at FROM used_listings WHERE source_id = 'coolaler' AND source_listing_id = ?`, [id]);
          if (known && ['sold', 'withdrawn'].includes(known.sale_status)) continue; // closed: no need to fetch again
          const threadPath = thread.href.replace(/\/post-\d+\/?$/, '/').replace(/(\.\d+)$/, '$1/');
          const detail = await fetchPage(threadPath);
          if (!detail) continue;
          if (await storeForumListing(db, RAW, { id, url: BASE + threadPath, forum: leaf.category, html: detail },
            () => save(db, key, runId, id, BASE + threadPath, detail, leaf.category))) threadsSaved += 1;
        }
        // Lists are ordered by last post: once a whole page is older than the start date, later pages are too.
        if (threads.every(thread => (thread.last || '').slice(0, 10) < SINCE)) break;
      }
    }
    await checkpoint({ done: true });
  } catch (error) {
    stopReason = error.message || error.code || error.name;
    if (!(error instanceof CrawlStop)) throw error;
  } finally {
    try {
      if (runId) await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ? WHERE id = ?',
        [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, (requester?.requests ?? 0), runId]);
    } finally { await db.close(); }
  }
  console.log(JSON.stringify({ runId, requests: requester?.requests ?? 0, threadsSeen, threadsSaved, stopReason, cursor }));
}

async function storeForumListing(db, raw, { id, url, forum, html }, saveListing) {
  await db.exec('BEGIN IMMEDIATE');
  try {
    const saved = await saveListing();
    if (saved) {
      fs.mkdirSync(raw, { recursive: true });
      fs.writeFileSync(path.join(raw, `${id}.html`), html);
      fs.writeFileSync(path.join(raw, `${id}.json`), JSON.stringify({ url, forum, fetchedAt: new Date().toISOString() }));
    }
    await db.exec('COMMIT');
    return saved;
  } catch (error) {
    await db.exec('ROLLBACK');
    throw error;
  }
}

async function save(db, key, runId, sourceId, url, html, forumName) {
  let parsed, error;
  try { parsed = parseThread(html, { url, forumName }); } catch (caught) { error = caught; }
  return saveParsed(db, { sourceId: 'coolaler', parserVersion: PARSER_VERSION, key, runId, listingId: sourceId, url, html, parsed, error });
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });

module.exports = { robotsAllows, save, hmacKey, storeForumListing };
