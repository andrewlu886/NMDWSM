// Collect Coolaler (滄者極限) used-sale threads for CPU, GPU, RAM and motherboards into data/used-sales.db.
// Polite by construction: robots.txt is read and honoured first, one request at a time with a fixed delay, an
// honest User-Agent, and the run stops (never retries around it) on a login wall, a challenge page, 403 or 429.
//   node scripts/used-sales/collect-coolaler.js --since=2025-01-01 [--max-requests=400] [--delay=5000]
const axios = require('axios');
const cheerio = require('cheerio');
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const store = require('./db');
const { PARSER_VERSION, parseThread } = require('./parse-coolaler');
const { saveParsed, sha256 } = require('./store-listing');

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

class StopRun extends Error {}
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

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
  const db = await store.init();
  const key = hmacKey();
  let requests = 0, robots = null, runId = null;

  const fetchPage = async (pathname) => {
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
    if ([401, 403, 429].includes(response.status) || response.status >= 500) {
      throw new StopRun(`HTTP ${response.status} on ${pathname}; stopping instead of retrying`);
    }
    const html = String(response.data);
    if (/cf-challenge|challenge-platform|Just a moment|請先登入|You must be logged-in/i.test(html)) {
      throw new StopRun(`challenge or login page on ${pathname}`);
    }
    if (response.status !== 200) return null;
    return html;
  };

  await db.run(`INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES ('coolaler', '滄者極限 二手物品販賣', ?)`, [BASE]);
  robots = await fetchPage('/robots.txt').catch(error => { throw error; }) || '';
  await db.run('UPDATE used_sources SET robots_checked_at = ?, robots_sha256 = ? WHERE id = ?',
    [new Date().toISOString(), sha256(robots), 'coolaler']);
  const run = await db.run(`INSERT INTO used_crawl_runs (source_id, mode, started_at, parser_version, requests)
    VALUES ('coolaler', ?, ?, ?, ?)`, [args.mode || 'trial', new Date().toISOString(), PARSER_VERSION, requests]);
  runId = run.lastID;

  let stopReason = null, threadsSeen = 0, threadsSaved = 0;
  try {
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

    for (const leaf of leaves) {
      for (let page = 1, html = leaf.html; html; page += 1) {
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
          const page = await fetchPage(threadPath);
          if (!page) continue;
          if (!await save(db, key, runId, id, BASE + threadPath, page, leaf.category)) continue;
          fs.mkdirSync(RAW, { recursive: true });
          fs.writeFileSync(path.join(RAW, `${id}.html`), page);
          // Sidecar for reparse.js: the forum gives the category fallback for single-item posts.
          fs.writeFileSync(path.join(RAW, `${id}.json`), JSON.stringify({ url: BASE + threadPath, forum: leaf.category, fetchedAt: new Date().toISOString() }));
          threadsSaved += 1;
        }
        // Lists are ordered by last post: once a whole page is older than the start date, later pages are too.
        if (threads.every(thread => (thread.last || '').slice(0, 10) < SINCE)) break;
        html = await fetchPage(`${leaf.pathname}page-${page + 1}`);
        await db.run('UPDATE used_crawl_runs SET cursor = ? WHERE id = ?', [JSON.stringify({ leaf: leaf.pathname, page: page + 1 }), runId]);
      }
    }
  } catch (error) {
    if (!(error instanceof StopRun)) throw error;
    stopReason = error.message;
  } finally {
    await db.run('UPDATE used_crawl_runs SET finished_at = ?, status = ?, stop_reason = ?, requests = ? WHERE id = ?',
      [new Date().toISOString(), stopReason ? 'stopped' : 'finished', stopReason, requests, runId]);
  }
  console.log(JSON.stringify({ runId, requests, threadsSeen, threadsSaved, stopReason }));
  await db.close();
}

async function save(db, key, runId, sourceId, url, html, forumName) {
  let parsed, error;
  try { parsed = parseThread(html, { url, forumName }); } catch (caught) { error = caught; }
  return saveParsed(db, { sourceId: 'coolaler', parserVersion: PARSER_VERSION, key, runId, listingId: sourceId, url, html, parsed, error });
}

if (require.main === module) main().catch(error => { console.error(error); process.exitCode = 1; });

module.exports = { robotsAllows, save, hmacKey };
