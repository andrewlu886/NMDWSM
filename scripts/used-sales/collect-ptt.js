// Local, resumable collection of seller-marked sold listings for the used-sales database.
const fs = require('node:fs');
const path = require('node:path');
const { randomBytes } = require('node:crypto');
const { setTimeout: sleep } = require('node:timers/promises');
const axios = require('axios');
const cheerio = require('cheerio');
const store = require('./db');
const { saveParsed, sha256 } = require('./store-listing');
const { buildScope } = require('./ptt-scope');
const { parsePtt, status, PARSER_VERSION } = require('./parse-ptt');

const BASE = 'https://www.ptt.cc';
const BOARD = '/bbs/HardwareSale/';
const HOME_PAGE = BOARD + 'index.html';
const SOURCE = 'ptt-hardwaresale';
const PRODUCT = 'NMDWSM-used-parts-collection';
const USER_AGENT = PRODUCT + '/1.0 (user-directed reference collection; OpenAI Codex)';
const SINCE = Date.parse('2025-01-01T00:00:00+08:00') / 1000;
const DAY = 86400;
const CACHE = path.resolve(__dirname, '../../.cache/used-sales');
const LOGS = path.join(CACHE, 'ptt');
const ARTICLE = /^\/bbs\/HardwareSale\/(M\.(\d+)\.A\.[0-9A-F]+)\.html$/i;
const INDEX = /^\/bbs\/HardwareSale\/index\d*\.html$/;
const CATEGORIES = ['cpu', 'motherboard', 'ram', 'gpu'];
const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const MODE = args.mode || 'daily';
const MAX_REQUESTS = Number(args['max-requests'] || (MODE === 'backfill' ? 100000 : 360));
const MIN_DELAY = 3500;
const DAILY_REPLY_RECHECK_LIMIT = 240;
const TEMPORARY_NETWORK_ERRORS = new Set(['ECONNRESET', 'ETIMEDOUT', 'ECONNABORTED', 'EAI_AGAIN', 'EPIPE']);
const TEMPORARY_HTTP_STATUS = new Set([500, 502, 503, 504, 520, 521, 522, 524, 525]);

const SCHEMA = "CREATE TABLE IF NOT EXISTS used_ptt_state (" +
  " id INTEGER PRIMARY KEY CHECK (id = 1), backfill_next TEXT, backfill_done INTEGER NOT NULL DEFAULT 0," +
  " head_next TEXT, head_until INTEGER, head_high INTEGER, head_through INTEGER, reply_sweep_started_at TEXT);" +
  "INSERT OR IGNORE INTO used_ptt_state (id) VALUES (1);" +
  "CREATE TABLE IF NOT EXISTS used_ptt_queue (" +
  " article_id TEXT PRIMARY KEY, pathname TEXT NOT NULL, posted_epoch INTEGER NOT NULL," +
  " priority INTEGER NOT NULL, observed_at TEXT, content_sha256 TEXT, result TEXT, review_json TEXT," +
  " recheck_at TEXT, scope_sha256 TEXT);" +
  "CREATE INDEX IF NOT EXISTS idx_ptt_pending ON used_ptt_queue(observed_at,priority DESC,posted_epoch DESC);" +
  "CREATE INDEX IF NOT EXISTS idx_ptt_recheck ON used_ptt_queue(recheck_at);" +
  "CREATE TABLE IF NOT EXISTS used_ptt_item_matches (" +
  " item_id INTEGER PRIMARY KEY REFERENCES used_sale_items(id) ON DELETE CASCADE," +
  " canonical_model TEXT NOT NULL, scope_key TEXT NOT NULL, scope_sha256 TEXT NOT NULL," +
  " source_item_no INTEGER NOT NULL, sold_evidence TEXT NOT NULL," +
  " item_status TEXT NOT NULL DEFAULT 'sold');" +
  "CREATE TABLE IF NOT EXISTS used_ptt_sold_articles (" +
  " article_id TEXT NOT NULL, content_sha256 TEXT NOT NULL, observed_at TEXT NOT NULL," +
  " url TEXT NOT NULL, title TEXT NOT NULL, seller_text TEXT NOT NULL," +
  " PRIMARY KEY(article_id,content_sha256));";

class StopRun extends Error {}

class TemporaryReadError extends StopRun {
  constructor(message, retryAfter) {
    super(message);
    this.retryAfter = retryAfter;
  }
}

async function retryTemporaryRead(read, { canRetry, wait = sleep, log = console.warn }) {
  try {
    return await read();
  } catch (error) {
    if (!(error instanceof TemporaryReadError) || !canRetry()) throw error;
    const header = String(error.retryAfter || '').trim();
    let delay = 60_000;
    if (header) {
      const requested = /^\d+$/.test(header) ? Number(header) * 1000 : Date.parse(header) - Date.now();
      if (!Number.isFinite(requested) || requested > 300_000) throw error;
      delay = Math.max(delay, requested);
    }
    log(error.message + '；等待 ' + Math.ceil(delay / 1000) + ' 秒後重試一次');
    await wait(delay);
    return read();
  }
}

function robotsPolicy(raw) {
  const groups = [];
  let group = { agents: [], fields: [] };
  for (const line of raw.split(/\r?\n/)) {
    const field = line.replace(/#.*$/, '').match(/^\s*([a-z-]+)\s*:\s*(.*?)\s*$/i);
    if (!field) continue;
    const name = field[1].toLowerCase();
    if (name === 'user-agent') {
      if (group.fields.length) { groups.push(group); group = { agents: [], fields: [] }; }
      group.agents.push(field[2].toLowerCase());
    } else if (group.agents.length) {
      group.fields.push([name, field[2]]);
    }
  }
  if (group.agents.length) groups.push(group);
  if (!groups.length) throw new StopRun('robots.txt 格式無法確認');
  const tokens = [PRODUCT.toLowerCase(), 'openai codex', 'codex'];
  const specific = groups.filter(g => g.agents.some(agent => tokens.includes(agent)));
  const applicable = specific.length ? specific : groups.filter(g => g.agents.includes('*'));
  const fields = applicable.flatMap(g => g.fields);
  const directives = fields.filter(([name]) => name === 'content-signal').map(([, value]) => value);
  const restricted = directives.some(value => /(?:^|,)\s*(?:search\s*=\s*no|use\s*=\s*none)\b/i.test(value));
  const delay = Math.max(MIN_DELAY, ...fields.filter(([name]) => name === 'crawl-delay').map(([, value]) => Number(value) * 1000).filter(Number.isFinite));
  const rules = fields.filter(([term, value]) => ['allow', 'disallow'].includes(term) && value.startsWith('/'))
    .map(([term, value]) => {
      const regex = value.replace(/[.+?^{}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*');
      return { allowed: term === 'allow', length: value.length, regex: new RegExp('^' + regex) };
    }).sort((a, b) => b.length - a.length || Number(b.allowed) - Number(a.allowed));
  return {
    delay, directives, allowed(pathname) {
      return !restricted && (rules.find(rule => rule.regex.test(pathname))?.allowed ?? true);
    }
  };
}

function parseIndex(html, now) {
  const $ = cheerio.load(html);
  const entries = [];
  const regular = $('.r-list-sep').length ? $('.r-list-sep').first().prevAll('.r-ent') : $('.r-ent');
  regular.find('.title a').each((_, node) => {
    const pathname = $(node).attr('href') || '';
    const match = ARTICLE.exec(pathname);
    const title = $(node).text().normalize('NFKC').trim();
    const epoch = Number(match?.[2]);
    if (match && epoch <= now && !/^\[公告|^\[板務/.test(title)) {
      entries.push({ id: match[1], pathname, epoch, sale: /^\[(?:賣|售)/.test(title), priority: status(title) === 'sold' ? 1 : 0 });
    }
  });
  const previous = $('.btn-group-paging a').filter((_, node) => $(node).text().includes('上頁')).attr('href');
  if (!$('.r-list-container').length || previous && !INDEX.test(previous)) throw new StopRun('看板頁面格式異常');
  return { entries, previous: previous || null };
}

function lock() {
  const file = path.join(LOGS, 'worker.pid');
  try {
    fs.writeFileSync(file, String(process.pid), { flag: 'wx' });
  } catch (error) {
    if (error.code !== 'EEXIST') throw error;
    const previous = Number(fs.readFileSync(file, 'utf8'));
    if (!Number.isSafeInteger(previous) || previous < 1) throw new Error('PTT 工作鎖格式異常');
    try { process.kill(previous, 0); return null; }
    catch (probe) { if (probe.code !== 'ESRCH') throw probe; }
    fs.renameSync(file, file + '.stale-' + Date.now());
    fs.writeFileSync(file, String(process.pid), { flag: 'wx' });
  }
  return () => fs.unlinkSync(file);
}

async function transaction(db, work) {
  await db.exec('BEGIN IMMEDIATE');
  try {
    const result = await work();
    await db.exec('COMMIT');
    return result;
  } catch (error) {
    await db.exec('ROLLBACK');
    throw error;
  }
}

function acceptable(item, match) {
  return match?.scopeKey && match.itemStatus === 'sold' && match.soldEvidence && !item.exclude_reason &&
    ['unit', 'kit'].includes(item.price_scope) && !item.needs_review &&
    (item.last_listed_price || item.confirmed_sale_price);
}

function replyLookbackStart(now) {
  const taipeiOffset = 8 * 3600_000;
  const local = new Date(now + taipeiOffset);
  const year = local.getUTCFullYear(), month = local.getUTCMonth() - 2;
  const day = Math.min(local.getUTCDate(), new Date(Date.UTC(year, month + 1, 0)).getUTCDate());
  local.setUTCDate(1);
  local.setUTCFullYear(year, month, day);
  return Math.max(SINCE, Math.floor((local.getTime() - taipeiOffset) / 1000));
}

async function recheckSellerReplies(db, lookup, startedAt, requestBudget) {
  const state = await db.get('SELECT reply_sweep_started_at FROM used_ptt_state WHERE id=1');
  const sweepStartedAt = state.reply_sweep_started_at || startedAt;
  const cutoff = replyLookbackStart(Date.parse(startedAt));
  const pending = `FROM used_ptt_queue WHERE posted_epoch >= ? AND observed_at < ? AND result <> 'unavailable'`;
  const params = [cutoff, sweepStartedAt];
  if (!state.reply_sweep_started_at) {
    await db.run('UPDATE used_ptt_state SET reply_sweep_started_at=? WHERE id=1', [sweepStartedAt]);
  }
  const budget = Math.min(DAILY_REPLY_RECHECK_LIMIT, Math.max(0, requestBudget));
  const entries = await db.all(`SELECT * ${pending} ORDER BY posted_epoch DESC,article_id DESC LIMIT ?`, [...params, budget]);
  let saved = 0;
  for (const entry of entries) saved += await lookup(entry);
  const { count: remaining } = await db.get(`SELECT COUNT(*) AS count ${pending}`, params);
  if (!remaining) await db.run('UPDATE used_ptt_state SET reply_sweep_started_at=NULL WHERE id=1');
  return { cutoff: new Date(cutoff * 1000).toISOString(), sweepStartedAt, checked: entries.length, saved, remaining };
}

async function storeSoldItems(db, { entry, parsed, accepted, previous, previousItem, scope, runId, key, url, html }) {
  let nextItemNo = 1 + Math.max(0, ...previous.map(item => item.item_no));
  const rows = accepted.map(row => {
    const prior = previousItem(row);
    row.item.item_no = prior?.item_no ?? nextItemNo++;
    row.item.first_observed_price = prior?.first_observed_price ?? row.item.first_observed_price;
    return row;
  });
  for (const old of previous.filter(row => row.item_status === 'sold')) {
    const current = rows.find(row => row.match.scopeKey === old.scope_key && row.match.itemNo === old.source_item_no);
    if (current) {
      current.item.confirmed_sale_price ??= old.confirmed_sale_price;
      current.item.last_listed_price ??= old.last_listed_price;
      continue;
    }
    const { id, listing_id, parser_version, source_item_no, scope_key, canonical_model, item_status, sold_evidence, ...item } = old;
    rows.push({ item, match: { itemNo: source_item_no, scopeKey: scope_key, canonical: canonical_model, itemStatus: item_status, soldEvidence: sold_evidence } });
  }
  const items = rows.map(({ item }) => item);
  const storedMatches = new Map(rows.map(({ item, match }) => [item.item_no, match]));
  const written = await saveParsed(db, { sourceId: SOURCE, parserVersion: PARSER_VERSION, runId, key, listingId: entry.article_id, url, html, reparse: true,
    parsed: { ...parsed, items, sale_status: 'sold', sale_status_evidence: accepted[0].match.soldEvidence, parse_status: 'parsed' } });
  if (!written) return 0;
  const listing = await db.get('SELECT id FROM used_listings WHERE source_id=? AND source_listing_id=?', [SOURCE, entry.article_id]);
  await db.run('UPDATE used_listings SET listing_group_id = ? WHERE id = ?', ['ptt:' + entry.article_id, listing.id]);
  const stored = await db.all('SELECT id, item_no FROM used_sale_items WHERE listing_id=? ORDER BY item_no', [listing.id]);
  for (const row of stored) {
    const match = storedMatches.get(row.item_no);
    await db.run('INSERT OR REPLACE INTO used_ptt_item_matches (item_id,canonical_model,scope_key,scope_sha256,source_item_no,sold_evidence,item_status) VALUES (?, ?, ?, ?, ?, ?, ?)',
      [row.id, match.canonical, match.scopeKey, scope.sha256, match.itemNo, match.soldEvidence, match.itemStatus]);
  }
  return stored.filter(row => !previous.some(old => old.item_no === row.item_no)).length;
}

async function saveArticle(db, entry, html, scope, runId, key, { sellerRepliesOnly = false } = {}) {
  const url = BASE + entry.pathname;
  const observed = new Date().toISOString();
  const parsed = parsePtt(html, { url, scope, observedAt: observed });
  const hash = sha256(html);
  const accepted = [], review = [];
  const matches = new Map(parsed.matches.map(match => [match.itemNo, match]));
  for (const item of parsed.items) {
    const match = matches.get(item.item_no);
    if (sellerRepliesOnly && match.soldEvidence !== 'seller_push') continue;
    if (acceptable(item, match)) {
      accepted.push({ item, match });
    }
    else if ((match.scopeKey || match.candidates.length || CATEGORIES.includes(item.category)) &&
      match.itemStatus === 'sold' && match.soldEvidence && item.exclude_reason !== 'new_not_used') {
      review.push({ item, match });
    }
  }
  return transaction(db, async () => {
    let added = 0;
    if (accepted.length) {
      const existing = await db.get('SELECT id FROM used_listings WHERE source_id = ? AND source_listing_id = ?', [SOURCE, entry.article_id]);
      const previous = existing ? await db.all('SELECT i.*,m.source_item_no,m.scope_key,m.canonical_model,m.item_status,m.sold_evidence FROM used_sale_items i JOIN used_ptt_item_matches m ON m.item_id = i.id WHERE i.listing_id = ?', [existing.id]) : [];
      const previousItem = row => previous.find(old => old.source_item_no === row.match.itemNo && old.scope_key === row.match.scopeKey);
      const missing = accepted.filter(row => !previousItem(row));
      if (missing.length || (!sellerRepliesOnly && entry.content_sha256 !== hash)) {
        added = await storeSoldItems(db, { entry, parsed, accepted: sellerRepliesOnly ? missing : accepted,
          previous, previousItem, scope, runId, key, url, html });
      }
    }
    if (parsed.matches.some(match => match.itemStatus === 'sold' && (match.scopeKey || match.candidates.length) &&
      (!sellerRepliesOnly || match.soldEvidence === 'seller_push'))) {
      await db.run('INSERT OR IGNORE INTO used_ptt_sold_articles VALUES (?,?,?,?,?,?)',
        [entry.article_id, hash, observed, url, parsed.title, parsed.seller_text]);
    }
    let result = sellerRepliesOnly && entry.result ? entry.result : 'no_eligible_sold';
    if (review.length && result !== 'saved') result = 'review';
    if (accepted.length) result = 'saved';
    await db.run('UPDATE used_ptt_queue SET observed_at=?, content_sha256=?, result=?, review_json=?, recheck_at=NULL, scope_sha256=? WHERE article_id=?',
      [observed, hash, result,
        (sellerRepliesOnly && entry.review_json) || (review.length ? JSON.stringify(review) : null), scope.sha256, entry.article_id]);
    return added;
  });
}

async function summarize(db) {
  const categories = await db.all("SELECT i.category, SUM(m.item_status='sold') AS sold, SUM(m.item_status='for_sale') AS active, COUNT(DISTINCT m.scope_key) AS models, COUNT(i.confirmed_sale_price) AS confirmedPrices, MIN(l.posted_at) AS oldest, MAX(l.posted_at) AS newest FROM used_ptt_item_matches m JOIN used_sale_items i ON i.id=m.item_id JOIN used_listings l ON l.id=i.listing_id GROUP BY i.category ORDER BY i.category");
  return {
    categories: CATEGORIES.map(category => categories.find(row => row.category === category) || { category, sold: 0, active: 0, models: 0, confirmedPrices: 0 }),
    soldArticles: (await db.get('SELECT COUNT(DISTINCT article_id) AS n FROM used_ptt_sold_articles')).n,
    queue: await db.all("SELECT COALESCE(result,'pending') AS result, COUNT(*) AS count, MIN(posted_epoch) AS oldestPostedEpoch FROM used_ptt_queue GROUP BY result"),
    state: await db.get('SELECT * FROM used_ptt_state WHERE id=1'),
    lastRun: await db.get('SELECT id, mode, started_at, finished_at, status, stop_reason, requests FROM used_crawl_runs WHERE source_id=? ORDER BY id DESC LIMIT 1', [SOURCE])
  };
}

async function main() {
  if (!['trial', 'backfill', 'daily', 'status'].includes(MODE) || !Number.isSafeInteger(MAX_REQUESTS) || MAX_REQUESTS < 2) throw new Error('Invalid mode or request budget');
  if (!fs.existsSync(store.DB_PATH)) throw new Error('Claude 的 used-sales.db 不存在');
  fs.mkdirSync(LOGS, { recursive: true });
  const release = MODE === 'status' ? null : lock();
  if (MODE !== 'status' && !release) { console.log('PTT 蒐集已在執行'); return; }
  const db = store.open();
  let runId, requests = 0, lastRequest = 0, policy, outcome = 'finished', reason = null;
  const startedAt = new Date().toISOString();
  const now = Math.floor(Date.parse(startedAt) / 1000);
  let replySweep;
  const readOnce = async pathname => {
    if (requests >= MAX_REQUESTS) throw new StopRun('本批請求額度用完，已儲存進度');
    if (pathname !== '/robots.txt' && !INDEX.test(pathname) && !ARTICLE.test(pathname)) throw new StopRun('網址不在 HardwareSale 範圍');
    if (policy && !policy.allowed(pathname)) throw new StopRun('robots.txt 不允許讀取 ' + pathname);
    const delay = (policy?.delay || MIN_DELAY) - (Date.now() - lastRequest);
    if (delay > 0) await sleep(delay);
    lastRequest = Date.now();
    requests++;
    await db.run('UPDATE used_crawl_runs SET requests=? WHERE id=?', [requests, runId]);
    let response;
    try {
      response = await axios.get(BASE + pathname, {
        headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
        timeout: 20000, maxRedirects: 0, maxContentLength: 2 * 1024 * 1024,
        responseType: 'text', validateStatus: () => true
      });
    } catch (error) {
      const message = '連線失敗 ' + (error.code || error.message) + ' ' + pathname;
      if (TEMPORARY_NETWORK_ERRORS.has(error.code)) throw new TemporaryReadError(message);
      throw new StopRun(message);
    }
    if (response.headers['cf-mitigated'] === 'challenge' ||
      /<form[^>]+action=["'][^"']*(?:over18|login)|<title>\s*(?:Just a moment|Attention Required|Access Denied)/i.test(response.data)) {
      throw new StopRun('遇到登入或驗證頁 ' + pathname);
    }
    if ([404, 410].includes(response.status) && ARTICLE.test(pathname)) return null;
    if (response.status !== 200) {
      const message = 'HTTP ' + response.status + ' ' + pathname;
      if (TEMPORARY_HTTP_STATUS.has(response.status)) throw new TemporaryReadError(message, response.headers['retry-after']);
      throw new StopRun(message);
    }
    return response.data;
  };
  const get = pathname => retryTemporaryRead(() => readOnce(pathname), { canRetry: () => requests < MAX_REQUESTS });
  const scan = async (pathname, cutoff) => {
    const { entries, previous } = parseIndex(await get(pathname), Math.floor(Date.now() / 1000));
    await transaction(db, async () => {
      for (const row of entries.filter(row => row.sale && row.epoch >= SINCE)) {
        await db.run('INSERT INTO used_ptt_queue (article_id,pathname,posted_epoch,priority) VALUES (?,?,?,?) ON CONFLICT(article_id) DO UPDATE SET recheck_at=CASE WHEN excluded.priority > used_ptt_queue.priority AND used_ptt_queue.result != ? THEN ? ELSE used_ptt_queue.recheck_at END, priority=MAX(used_ptt_queue.priority,excluded.priority)',
          [row.id, row.pathname, row.epoch, row.priority, 'saved', new Date().toISOString()]);
      }
    });
    return { next: entries.length && entries.every(row => row.epoch < cutoff) ? null : previous, high: Math.max(0, ...entries.map(row => row.epoch)) };
  };
  const lookup = async (entry, scope, key, options) => {
    const html = await get(entry.pathname);
    if (html === null) {
      await db.run("UPDATE used_ptt_queue SET observed_at=?, result='unavailable', recheck_at=NULL WHERE article_id=?", [new Date().toISOString(), entry.article_id]);
      return 0;
    }
    return saveArticle(db, entry, html, scope, runId, key, options);
  };
  try {
    await db.exec('PRAGMA busy_timeout=20000; PRAGMA foreign_keys=ON;');
    if (MODE === 'status') { console.log(JSON.stringify(await summarize(db), null, 2)); return; }
    await db.exec(SCHEMA);
    if (!(await db.all('PRAGMA table_info(used_ptt_item_matches)')).some(column => column.name === 'item_status')) {
      await db.exec("ALTER TABLE used_ptt_item_matches ADD COLUMN item_status TEXT NOT NULL DEFAULT 'sold'");
    }
    if (!(await db.all('PRAGMA table_info(used_ptt_state)')).some(column => column.name === 'reply_sweep_started_at')) {
      await db.exec('ALTER TABLE used_ptt_state ADD COLUMN reply_sweep_started_at TEXT');
    }
    if (MODE === 'backfill') {
      await db.run("UPDATE used_ptt_queue SET observed_at=NULL,content_sha256=NULL,result=NULL WHERE observed_at IS NOT NULL AND NOT EXISTS (SELECT 1 FROM used_crawl_runs WHERE source_id=? AND parser_version=?)",
        [SOURCE, PARSER_VERSION]);
    }
    const scope = buildScope();
    const scopeFile = path.join(LOGS, 'scope-' + scope.sha256.slice(0, 16) + '.json');
    if (!fs.existsSync(scopeFile)) fs.writeFileSync(scopeFile, JSON.stringify(scope, null, 2), { flag: 'wx' });
    const keyFile = path.join(CACHE, 'seller-hmac.key');
    if (!fs.existsSync(keyFile)) fs.writeFileSync(keyFile, randomBytes(32).toString('hex'), { flag: 'wx' });
    const key = fs.readFileSync(keyFile, 'utf8').trim();
    await db.run('INSERT OR IGNORE INTO used_sources (id, name, base_url) VALUES (?,?,?)', [SOURCE, 'PTT HardwareSale', BASE + BOARD]);
    const source = await db.get('SELECT enabled,disabled_reason FROM used_sources WHERE id=?', [SOURCE]);
    if (!source.enabled) throw new StopRun(source.disabled_reason || 'PTT 來源已停用');
    runId = (await db.run("INSERT INTO used_crawl_runs (source_id,mode,started_at,parser_version) VALUES (?,?,?,?)",
      [SOURCE, MODE, new Date().toISOString(), PARSER_VERSION])).lastID;
    const raw = await get('/robots.txt');
    policy = robotsPolicy(raw);
    fs.writeFileSync(path.join(LOGS, 'robots-' + runId + '.txt'), raw, { flag: 'wx' });
    await db.run('UPDATE used_sources SET robots_checked_at=?, robots_sha256=? WHERE id=?', [new Date().toISOString(), sha256(raw), SOURCE]);
    if (!policy.allowed(HOME_PAGE)) throw new StopRun('robots.txt 不允許這個蒐集程式讀取 HardwareSale');
    let state = await db.get('SELECT * FROM used_ptt_state WHERE id=1');
    if (MODE === 'daily' && state.head_through) {
      if (!state.head_next) {
        await db.run('UPDATE used_ptt_state SET head_next=?,head_until=?,head_high=0 WHERE id=1', [HOME_PAGE, Math.max(SINCE, state.head_through - 2 * DAY)]);
        state = await db.get('SELECT * FROM used_ptt_state WHERE id=1');
      }
      while (state.head_next) {
        const { next, high } = await scan(state.head_next, state.head_until);
        const maximum = Math.max(state.head_through, state.head_high, high);
        await db.run('UPDATE used_ptt_state SET head_next=?,head_high=?,head_through=? WHERE id=1', [next, maximum, next ? state.head_through : maximum]);
        state = await db.get('SELECT * FROM used_ptt_state WHERE id=1');
      }
      const recheck = await db.all('SELECT * FROM used_ptt_queue WHERE observed_at IS NOT NULL AND recheck_at<=? ORDER BY priority DESC,recheck_at LIMIT 60', [new Date().toISOString()]);
      for (const entry of recheck) await lookup(entry, scope, key);
    }
    for (;;) {
      state = await db.get('SELECT * FROM used_ptt_state WHERE id=1');
      if (!state.backfill_done) {
        const { next, high } = await scan(state.backfill_next || HOME_PAGE, SINCE);
        await db.run('UPDATE used_ptt_state SET backfill_next=?,backfill_done=?,head_through=COALESCE(head_through,?) WHERE id=1',
          [next, next ? 0 : 1, high || now]);
      }
      const batch = await db.all('SELECT * FROM used_ptt_queue WHERE observed_at IS NULL ORDER BY priority DESC,posted_epoch DESC LIMIT 24');
      for (const entry of batch) await lookup(entry, scope, key);
      if (state.backfill_done && !batch.length) break;
    }
    if (MODE === 'daily') {
      replySweep = await recheckSellerReplies(db, entry => lookup(entry, scope, key, { sellerRepliesOnly: true }),
        startedAt, MAX_REQUESTS - requests);
    }
  } catch (error) {
    reason = error.message;
    outcome = error instanceof StopRun ? 'stopped' : 'failed';
    if (outcome === 'failed') process.exitCode = 1;
    console.error(outcome + ': ' + reason);
  } finally {
    try {
      if (runId) {
        const cursor = await db.get('SELECT * FROM used_ptt_state WHERE id=1');
        await db.run('UPDATE used_crawl_runs SET finished_at=?,status=?,stop_reason=?,requests=?,cursor=? WHERE id=?',
          [new Date().toISOString(), outcome, reason, requests, JSON.stringify(cursor), runId]);
        const report = await summarize(db);
        if (replySweep) report.replySweep = replySweep;
        fs.writeFileSync(path.join(LOGS, 'run-' + runId + '.json'), JSON.stringify(report, null, 2), { flag: 'wx' });
        console.log(JSON.stringify(report, null, 2));
      }
    } finally {
      await db.close();
      if (release) release();
    }
  }
}

if (require.main === module) main().catch(error => { console.error(error.message); process.exitCode = 1; });
module.exports = { robotsPolicy, parseIndex, acceptable, retryTemporaryRead, TemporaryReadError, replyLookbackStart, recheckSellerReplies };
