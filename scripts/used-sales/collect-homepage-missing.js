// Targeted PTT HardwareSale sold-listing collector for homepage hardware_reference_prices models
// that do not yet have sold records in data/used-sales.db.
// Respects robots.txt and MIN_DELAY (3.5s) just like collect-ptt.js.
const fs = require('node:fs');
const path = require('node:path');
const { randomBytes } = require('node:crypto');
const { setTimeout: sleep } = require('node:timers/promises');
const { DatabaseSync } = require('node:sqlite');
const axios = require('axios');
const cheerio = require('cheerio');
const store = require('./db');
const { saveParsed, sha256 } = require('./store-listing');
const { buildScope, matchScope, norm } = require('./ptt-scope');
const { parsePtt, status, PARSER_VERSION } = require('./parse-ptt');
const { robotsPolicy, acceptable, retryTemporaryRead, TemporaryReadError } = require('./collect-ptt');
const { classifyMarket } = require('./classify-market');
const { exportSold } = require('./report');
const { exportPriceSummary } = require('./export-price-summary');

const BASE = 'https://www.ptt.cc';
const BOARD = '/bbs/HardwareSale/';
const SOURCE = 'ptt-hardwaresale';
const USER_AGENT = 'NMDWSM-used-parts-collection/1.0 (user-directed reference collection; OpenAI Codex)';
const SINCE = Date.parse('2025-01-01T00:00:00+08:00') / 1000;
const MIN_DELAY = 3500;
const ARTICLE_RE = /^\/bbs\/HardwareSale\/(M\.(\d+)\.A\.[0-9A-F]+)\.html$/i;
const CATEGORIES = ['cpu', 'motherboard', 'ram', 'gpu'];
const CACHE = path.resolve(__dirname, '../../.cache/used-sales');
const EXPORTS = path.join(CACHE, 'exports');
const LOGS = path.join(CACHE, 'ptt');
const REF_DB_PATH = path.resolve(__dirname, '../../public/nmdwsm.db');

const args = Object.fromEntries(process.argv.slice(2).map(a => a.replace(/^--/, '').split('=')));
const MAX_REQUESTS = Number(args['max-requests'] || 180);
const MAX_PAGES_PER_TERM = Number(args['max-pages'] || 3);
const ONLY_SOLD_TITLE = args['all-titles'] ? false : true;
const CATEGORIES_FILTER = args.categories ? new Set(args.categories.split(',')) : null;
const SEED_FILE = args['seed-file'] || null;

class StopRun extends Error {}

function loadHomepageMissingModels(scope, soldKeys) {
  const refDb = new DatabaseSync(REF_DB_PATH, { readOnly: true });
  let rows;
  try {
    rows = refDb.prepare(
      "SELECT DISTINCT LOWER(category) AS category, brand, model FROM hardware_reference_prices WHERE price_ntd > 0 AND offer_type = 'standalone' ORDER BY category, brand, model"
    ).all();
  } finally {
    refDb.close();
  }
  const missing = [];
  const alreadySold = [];
  for (const r of rows) {
    if (CATEGORIES_FILTER && !CATEGORIES_FILTER.has(r.category)) continue;
    const fullName = r.brand && !r.model.toLowerCase().startsWith(r.brand.toLowerCase()) ? `${r.brand} ${r.model}` : r.model;
    const m1 = matchScope(fullName, scope, r.category);
    const m2 = m1.level === 'exact_alias' ? m1 : matchScope(r.model, scope, r.category);
    const hit = m2.level === 'exact_alias' ? m2.matches[0] : null;
    if (!hit) continue;
    if (soldKeys.has(`${r.category}:${norm(hit.canonical)}`)) {
      alreadySold.push({ ...r, fullName, scopeKey: hit.key, canonical: hit.canonical });
    } else {
      missing.push({ ...r, fullName, scopeKey: hit.key, canonical: hit.canonical });
    }
  }
  return { missing, alreadySold };
}

function buildSearchTerms(missing) {
  const terms = [];
  const seen = new Set();
  const add = (term, category, priority = 1) => {
    const clean = String(term || '').trim();
    const key = clean.toLowerCase();
    if (!clean || seen.has(key)) return;
    seen.add(key);
    terms.push({ term: clean, category, priority });
  };

  // 1. CPU exact missing models (highest precision)
  for (const m of missing.filter(x => x.category === 'cpu')) {
    const code = m.model.match(/\b(\d{4}[A-Z0-9]*)\b/i)?.[1];
    add(code || m.model, 'cpu', 3);
  }

  // 2. GPU missing series (prioritize newly-added 3080/3090/9060XT + 50 series)
  const gpuSeriesOrder = [
    ['RTX3080TI', '3080ti'],
    ['RTX3080', '3080'],
    ['RTX3090TI', '3090ti'],
    ['RTX3090', '3090'],
    ['RX9060XT', '9060xt'],
    ['RTX5060TI', '5060ti'],
    ['RTX5060', '5060'],
    ['RTX5070', '5070'],
    ['RTX5080', '5080']
  ];
  const gpuNorms = missing.filter(x => x.category === 'gpu').map(x => norm(x.fullName));
  for (const [token, query] of gpuSeriesOrder) {
    if (gpuNorms.some(n => n.includes(token))) add(query, 'gpu', 3);
  }

  // 3. Motherboard missing chipsets/models
  const mbMissing = missing.filter(x => x.category === 'motherboard');
  const mbChips = new Set();
  for (const m of mbMissing) {
    const chip = m.model.match(/\b([ABHQXZ]\d{3}[A-Z]?)\b/i)?.[1]?.toUpperCase();
    if (chip) mbChips.add(chip);
  }
  for (const chip of [...mbChips].sort()) add(chip, 'motherboard', 2);

  // 4. RAM missing series
  const ramMissing = missing.filter(x => x.category === 'ram');
  const ramSeries = ['Lancer', 'Flare X5', 'Ripjaws', 'Trident Z5', 'VENGEANCE', 'DOMINATOR', 'Crucial PRO', 'FURY Beast'];
  for (const s of ramSeries) {
    if (ramMissing.some(x => x.fullName.toLowerCase().includes(s.toLowerCase()))) add(s, 'ram', 1);
  }

  return terms.sort((a, b) => b.priority - a.priority);
}

function parseSearchPage(html, now) {
  const $ = cheerio.load(html);
  const entries = [];
  $('.r-ent .title a').each((_, node) => {
    const pathname = $(node).attr('href') || '';
    const match = ARTICLE_RE.exec(pathname);
    const title = $(node).text().normalize('NFKC').trim();
    const epoch = Number(match?.[2]);
    if (match && epoch <= now && !/^\[公告|^\[板務/.test(title)) {
      entries.push({
        article_id: match[1],
        pathname,
        posted_epoch: epoch,
        title,
        sale: /^\[(?:賣|售)/.test(title),
        soldTitle: status(title) === 'sold'
      });
    }
  });
  const previous = $('.btn-group-paging a').filter((_, node) => $(node).text().includes('上頁')).attr('href') || null;
  return { entries, previous };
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
  const written = await saveParsed(db, {
    sourceId: SOURCE, parserVersion: PARSER_VERSION, runId, key, listingId: entry.article_id, url, html, reparse: true,
    parsed: { ...parsed, items, sale_status: 'sold', sale_status_evidence: accepted[0].match.soldEvidence, parse_status: 'parsed' }
  });
  if (!written) return 0;
  const listing = await db.get('SELECT id FROM used_listings WHERE source_id=? AND source_listing_id=?', [SOURCE, entry.article_id]);
  await db.run('UPDATE used_listings SET listing_group_id = ? WHERE id = ?', ['ptt:' + entry.article_id, listing.id]);
  const stored = await db.all('SELECT id, item_no FROM used_sale_items WHERE listing_id=? ORDER BY item_no', [listing.id]);
  for (const row of stored) {
    const match = storedMatches.get(row.item_no);
    await db.run(
      'INSERT OR REPLACE INTO used_ptt_item_matches (item_id,canonical_model,scope_key,scope_sha256,source_item_no,sold_evidence,item_status) VALUES (?, ?, ?, ?, ?, ?, ?)',
      [row.id, match.canonical, match.scopeKey, scope.sha256, match.itemNo, match.soldEvidence, match.itemStatus]
    );
  }
  return stored.filter(row => !previous.some(old => old.item_no === row.item_no)).length;
}

async function main() {
  fs.mkdirSync(LOGS, { recursive: true });
  fs.mkdirSync(EXPORTS, { recursive: true });
  const scope = buildScope();
  const db = store.open();
  let runId, requests = 0, lastRequest = 0, policy;
  const startedAt = new Date().toISOString();
  const now = Math.floor(Date.parse(startedAt) / 1000);
  const keyFile = path.join(CACHE, 'seller-hmac.key');
  if (!fs.existsSync(keyFile)) fs.writeFileSync(keyFile, randomBytes(32).toString('hex'), { flag: 'wx' });
  const key = fs.readFileSync(keyFile, 'utf8').trim();

  const readOnce = async pathname => {
    if (requests >= MAX_REQUESTS) throw new StopRun('本批請求額度用完');
    if (policy && !policy.allowed(pathname)) throw new StopRun('robots.txt 不允許 ' + pathname);
    const delay = (policy?.delay || MIN_DELAY) - (Date.now() - lastRequest);
    if (delay > 0) await sleep(delay);
    lastRequest = Date.now();
    requests++;
    if (runId) await db.run('UPDATE used_crawl_runs SET requests=? WHERE id=?', [requests, runId]);
    let response;
    try {
      response = await axios.get(BASE + pathname, {
        headers: { 'User-Agent': USER_AGENT, 'Accept-Language': 'zh-TW' },
        timeout: 20000, maxRedirects: 0, maxContentLength: 2 * 1024 * 1024,
        responseType: 'text', validateStatus: () => true
      });
    } catch (error) {
      const msg = '連線失敗 ' + (error.code || error.message);
      if (['ECONNRESET', 'ETIMEDOUT', 'ECONNABORTED', 'EAI_AGAIN', 'EPIPE'].includes(error.code)) throw new TemporaryReadError(msg);
      throw new StopRun(msg);
    }
    if ([404, 410].includes(response.status) && ARTICLE_RE.test(pathname)) return null;
    if (response.status !== 200) {
      if ([500, 502, 503, 504, 520, 521, 522, 524, 525].includes(response.status)) {
        throw new TemporaryReadError('HTTP ' + response.status, response.headers['retry-after']);
      }
      throw new StopRun('HTTP ' + response.status + ' ' + pathname);
    }
    return response.data;
  };
  const get = pathname => retryTemporaryRead(() => readOnce(pathname), { canRetry: () => requests < MAX_REQUESTS });

  const stats = {
    startedAt,
    maxRequests: MAX_REQUESTS,
    termsSearched: 0,
    candidateArticles: 0,
    fetchedArticles: 0,
    savedNewItems: 0,
    savedArticles: [],
    reviewItems: [],
    stopReason: null
  };

  try {
    await db.exec('PRAGMA busy_timeout=20000; PRAGMA foreign_keys=ON;');
    const soldRows = await db.all('SELECT 類別, 對應型號 FROM used_sales_sold');
    const soldKeys = new Set(soldRows.map(r => `${r['類別']}:${norm(r['對應型號'])}`));
    const { missing, alreadySold } = loadHomepageMissingModels(scope, soldKeys);
    const missingScopeKeys = new Set(missing.map(m => m.scopeKey));
    const terms = buildSearchTerms(missing);
    console.error(`[init] homepage missing=${missing.length}, alreadySold=${alreadySold.length}, searchTerms=${terms.length}`);

    runId = (await db.run(
      "INSERT INTO used_crawl_runs (source_id,mode,started_at,parser_version) VALUES (?,?,?,?)",
      [SOURCE, 'homepage_missing', startedAt, PARSER_VERSION]
    )).lastID;

    const rawRobots = await get('/robots.txt');
    policy = robotsPolicy(rawRobots);

    // Phase 0: Seed high-confidence candidate URLs (e.g. recovered from desktop backups)
    const candidates = new Map();
    const existingQueue = new Map(
      (await db.all('SELECT article_id, result, scope_sha256, content_sha256 FROM used_ptt_queue')).map(r => [r.article_id, r])
    );

    if (SEED_FILE && fs.existsSync(SEED_FILE)) {
      const seedData = JSON.parse(fs.readFileSync(SEED_FILE, 'utf8'));
      const list = Array.isArray(seedData) ? seedData : (seedData.review || []);
      for (const rec of list) {
        if (rec.source_id !== 'ptt-hardwaresale' || rec.exclude_reason !== 'outside_image_scope') continue;
        const m = ARTICLE_RE.exec(String(rec.url || '').replace(BASE, ''));
        if (!m) continue;
        const prev = existingQueue.get(m[1]);
        if (prev && prev.scope_sha256 === scope.sha256) continue;
        if (!candidates.has(m[1])) {
          candidates.set(m[1], {
            article_id: m[1],
            pathname: m[0],
            posted_epoch: Number(m[2]),
            title: rec.title || rec.model_text || '',
            sale: true,
            soldTitle: true,
            seeded: true,
            matchedTerms: ['backup_outside_scope'],
            category: rec.category
          });
        }
      }
      console.error(`[seed] loaded ${candidates.size} high-confidence PTT articles from backup seed`);
    }

    // Phase 1: Discover candidate articles from PTT search for each missing term
    for (const { term, category } of terms) {
      if (requests >= Math.floor(MAX_REQUESTS * 0.4)) break; // keep at least 60% budget for article fetches
      let nextPath = `${BOARD}search?q=${encodeURIComponent(term)}`;
      let pages = 0;
      stats.termsSearched++;
      while (nextPath && pages < MAX_PAGES_PER_TERM && requests < Math.floor(MAX_REQUESTS * 0.4)) {
        const html = await get(nextPath);
        pages++;
        const { entries, previous } = parseSearchPage(html, now);
        let allOlder = entries.length > 0;
        for (const e of entries) {
          if (e.posted_epoch >= SINCE) allOlder = false;
          if (!e.sale || e.posted_epoch < SINCE) continue;
          if (ONLY_SOLD_TITLE && !e.soldTitle) continue;
          const prev = existingQueue.get(e.article_id);
          // Skip if already checked with the latest scope
          if (prev && prev.scope_sha256 === scope.sha256) continue;
          if (!candidates.has(e.article_id)) {
            candidates.set(e.article_id, { ...e, matchedTerms: [term], category });
          } else {
            candidates.get(e.article_id).matchedTerms.push(term);
          }
        }
        if (allOlder || !previous) break;
        nextPath = previous;
      }
      console.error(`[search] term="${term}" (${category}) pages=${pages} totalCandidates=${candidates.size} req=${requests}`);
    }

    const sortedCandidates = [...candidates.values()].sort(
      (a, b) => Number(Boolean(b.seeded)) - Number(Boolean(a.seeded)) || Number(b.soldTitle) - Number(a.soldTitle) || b.posted_epoch - a.posted_epoch
    );
    stats.candidateArticles = sortedCandidates.length;
    console.error(`[fetch] fetching up to ${sortedCandidates.length} candidate articles (remaining budget=${MAX_REQUESTS - requests})`);

    // Phase 2: Fetch & parse candidate articles
    for (const entry of sortedCandidates) {
      if (requests >= MAX_REQUESTS) break;
      const html = await get(entry.pathname);
      stats.fetchedArticles++;
      const observed = new Date().toISOString();
      if (html === null) {
        await db.run(
          "INSERT INTO used_ptt_queue (article_id,pathname,posted_epoch,priority,observed_at,result,scope_sha256) VALUES (?,?,?,?,?,'unavailable',?) ON CONFLICT(article_id) DO UPDATE SET observed_at=excluded.observed_at,result='unavailable',scope_sha256=excluded.scope_sha256",
          [entry.article_id, entry.pathname, entry.posted_epoch, 1, observed, scope.sha256]
        );
        continue;
      }
      const url = BASE + entry.pathname;
      const parsed = parsePtt(html, { url, scope, observedAt: observed });
      const hash = sha256(html);
      const accepted = [];
      const review = [];
      const matches = new Map(parsed.matches.map(m => [m.itemNo, m]));

      for (const item of parsed.items) {
        const match = matches.get(item.item_no);
        if (acceptable(item, match)) {
          accepted.push({ item, match });
        } else if (
          (match.scopeKey || match.candidates.length || CATEGORIES.includes(item.category)) &&
          match.itemStatus === 'sold' && match.soldEvidence && item.exclude_reason !== 'new_not_used'
        ) {
          review.push({ item, match });
          stats.reviewItems.push({
            article_id: entry.article_id,
            url,
            title: parsed.title,
            posted_at: parsed.posted_at,
            matchedTerms: entry.matchedTerms,
            category: item.category,
            model_text: item.model_text,
            price: item.confirmed_sale_price || item.last_listed_price || item.first_observed_price || null,
            price_scope: item.price_scope,
            exclude_reason: item.exclude_reason || null,
            needs_review: Boolean(item.needs_review),
            scopeLevel: match.scopeKey ? 'exact_alias' : (match.candidates.length ? 'ambiguous' : 'unmatched'),
            canonical: match.canonical || null,
            candidates: match.candidates || [],
            soldEvidence: match.soldEvidence
          });
        }
      }

      const added = await transaction(db, async () => {
        let count = 0;
        if (accepted.length) {
          const existing = await db.get('SELECT id FROM used_listings WHERE source_id = ? AND source_listing_id = ?', [SOURCE, entry.article_id]);
          const previous = existing
            ? await db.all('SELECT i.*,m.source_item_no,m.scope_key,m.canonical_model,m.item_status,m.sold_evidence FROM used_sale_items i JOIN used_ptt_item_matches m ON m.item_id = i.id WHERE i.listing_id = ?', [existing.id])
            : [];
          const previousItem = row => previous.find(old => old.source_item_no === row.match.itemNo && old.scope_key === row.match.scopeKey);
          count = await storeSoldItems(db, { entry, parsed, accepted, previous, previousItem, scope, runId, key, url, html });
          if (count > 0) {
            stats.savedNewItems += count;
            stats.savedArticles.push({
              article_id: entry.article_id,
              url,
              title: parsed.title,
              added: count,
              models: accepted.map(a => ({
                category: a.item.category,
                canonical: a.match.canonical,
                isHomepageMissing: missingScopeKeys.has(a.match.scopeKey),
                price: a.item.confirmed_sale_price || a.item.last_listed_price
              }))
            });
          }
        }
        if (parsed.matches.some(m => m.itemStatus === 'sold' && (m.scopeKey || m.candidates.length))) {
          await db.run('INSERT OR IGNORE INTO used_ptt_sold_articles VALUES (?,?,?,?,?,?)',
            [entry.article_id, hash, observed, url, parsed.title, parsed.seller_text]);
        }
        let result = 'no_eligible_sold';
        if (review.length) result = 'review';
        if (accepted.length) result = 'saved';
        await db.run(
          'INSERT INTO used_ptt_queue (article_id,pathname,posted_epoch,priority,observed_at,content_sha256,result,review_json,recheck_at,scope_sha256) VALUES (?,?,?,?,?,?,?,?,NULL,?) ON CONFLICT(article_id) DO UPDATE SET observed_at=excluded.observed_at,content_sha256=excluded.content_sha256,result=excluded.result,review_json=excluded.review_json,recheck_at=NULL,scope_sha256=excluded.scope_sha256',
          [entry.article_id, entry.pathname, entry.posted_epoch, entry.soldTitle ? 1 : 0, observed, hash, result, review.length ? JSON.stringify(review) : null, scope.sha256]
        );
        return count;
      });
      if (added > 0) {
        console.error(`[saved] ${entry.article_id} +${added} (${accepted.map(a => a.match.canonical).join(', ')})`);
      }
    }
  } catch (error) {
    stats.stopReason = error.message;
    if (!(error instanceof StopRun)) {
      console.error('[error]', error.message);
      process.exitCode = 1;
    }
  } finally {
    if (runId) {
      await db.run(
        'UPDATE used_crawl_runs SET finished_at=?,status=?,stop_reason=?,requests=? WHERE id=?',
        [new Date().toISOString(), stats.stopReason ? 'stopped' : 'finished', stats.stopReason, requests, runId]
      );
    }
    await db.close();
  }

  // Phase 3: Re-classify & export CSVs + price summary
  const classified = await classifyMarket();
  const db2 = store.open();
  let exportedSold, priceSummary;
  try {
    exportedSold = await exportSold(db2);
    priceSummary = await exportPriceSummary(db2);
  } finally {
    await db2.close();
  }

  const outPath = path.join(EXPORTS, 'homepage-missing-review.json');
  const payload = { ...stats, requests, exportedSold, priceSummary, classifiedSummary: classified.report };
  fs.writeFileSync(outPath, JSON.stringify(payload, null, 2));
  console.log(JSON.stringify({
    outPath,
    requests,
    termsSearched: stats.termsSearched,
    candidateArticles: stats.candidateArticles,
    fetchedArticles: stats.fetchedArticles,
    savedNewItems: stats.savedNewItems,
    reviewItemsCount: stats.reviewItems.length,
    exportedSold,
    priceSummary,
    stopReason: stats.stopReason
  }, null, 2));
}

main().catch(err => { console.error(err); process.exitCode = 1; });
