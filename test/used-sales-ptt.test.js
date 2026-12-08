const test = require('node:test');
const assert = require('node:assert/strict');
const sqlite3 = require('sqlite3');
const { parsePtt, price, status, confirmed } = require('../scripts/used-sales/parse-ptt');
const { matchScope } = require('../scripts/used-sales/ptt-scope');
const { acceptable, retryTemporaryRead, TemporaryReadError, replyLookbackStart, recheckSellerReplies } = require('../scripts/used-sales/collect-ptt');
const { saveParsed } = require('../scripts/used-sales/store-listing');
const scope = { items: [
  { category: 'cpu', canonical: 'i5-12400', key: 'cpu:12400', aliases: ['I512400', '12400'] },
  { category: 'cpu', canonical: 'i5-12400F', key: 'cpu:12400F', aliases: ['I512400F', '12400F'] },
  { category: 'cpu', canonical: 'R7-7700', key: 'cpu:r77700', aliases: ['R77700', 'RYZEN77700', '7700'] },
  { category: 'cpu', canonical: 'R3-4100', key: 'cpu:r34100', aliases: ['R34100', 'RYZEN34100', '4100'] },
  { category: 'motherboard', canonical: 'asus tuf gaming b550m-plus wifi ii', key: 'mb:b550', aliases: ['ASUSTUFGAMINGB550MPLUSWIFIII', 'TUFGAMINGB550MPLUSWIFIII'] },
  { category: 'ram', canonical: 'Kingston KF432C16BBK2/32', key: 'ram:kit', aliases: ['KF432C16BBK232'] }
] };
const url = 'https://www.ptt.cc/bbs/HardwareSale/M.1767225600.A.123.html';
function article(title, body, pushes = '') {
  return `<div id="main-content"><div class="article-metaline"><span class="article-meta-tag">作者</span><span class="article-meta-value">seller (name)</span></div><div class="article-metaline"><span class="article-meta-tag">標題</span><span class="article-meta-value">${title}</span></div>\n${body}\n--\n${pushes}</div>`;
}
function parse(title, body, pushes) { return parsePtt(article(title, body, pushes), { url, scope, observedAt: '2026-02-02T00:00:00Z' }); }
function push(author, text) { return `<div class="push"><span class="push-userid">${author}</span><span class="push-content">: ${text}</span><span class="push-ipdatetime"> 01/02 12:34</span></div>`; }

test('PTT retries a temporary read once and respects Retry-After', async () => {
  let calls = 0;
  const delays = [];
  const result = await retryTemporaryRead(async () => {
    if (++calls === 1) throw new TemporaryReadError('HTTP 521', '90');
    return 'article';
  }, { canRetry: () => true, wait: async ms => delays.push(ms), log: () => {} });
  assert.equal(result, 'article');
  assert.equal(calls, 2);
  assert.deepEqual(delays, [90_000]);
});

test('PTT stops after a second transient failure and never retries an access denial', async () => {
  const options = { canRetry: () => true, wait: async () => {}, log: () => {} };
  let transientCalls = 0;
  await assert.rejects(retryTemporaryRead(async () => {
    transientCalls++;
    throw new TemporaryReadError('ECONNRESET');
  }, options), /ECONNRESET/);
  assert.equal(transientCalls, 2);
  let deniedCalls = 0;
  await assert.rejects(retryTemporaryRead(async () => {
    deniedCalls++;
    throw new Error('HTTP 429');
  }, options), /HTTP 429/);
  assert.equal(deniedCalls, 1);
});

test('CPU suffixes must match completely', () => {
  assert.equal(matchScope('Intel i5-12400F', scope).matches[0].canonical, 'i5-12400F');
  assert.equal(matchScope('12400FS', scope).level, 'unmatched');
});
test('matching never substitutes an AMD CPU for an Intel part or a drawing tablet', () => {
  assert.equal(matchScope('Intel Core i7-7700', scope).level, 'unmatched');
  assert.equal(matchScope('Wacom Intuos CTL-4100 繪圖板', scope).level, 'unmatched');
  assert.equal(matchScope('AMD R7 7700', scope).matches[0].canonical, 'R7-7700');
  assert.equal(matchScope('12700KF 散片', scope).level, 'unmatched');
});
test('multiline CPU and board sharing a single price are a lot', () => {
  const r = parse('[賣/桃園/皆可] 12400 B760', '◎硬體型號：Intel 12400有內顯\nTUF B760m DDR4\nJonsbo塔扇\n◎欲售價格：$6500');
  assert.equal(r.items[0].price_scope, 'lot_total');
  assert.equal(r.items[0].exclude_reason, 'bundle_total_only');
});
test('sold title supplies status, not a confirmed transaction price', () => {
  const r = parse('[賣/台北/皆可] 已售出 i5-12400F', '◎硬體型號：Intel i5-12400F\n◎欲售價格：$4000\n◎品樣狀況：二手正常\n◎聯絡方式：LINE abc123');
  assert.equal(r.items[0].last_listed_price, 4000);
  assert.equal(r.matches[0].itemStatus, 'sold');
  assert.equal(r.items[0].confirmed_sale_price, null);
  assert.ok(!JSON.stringify(r.items).includes('abc123'));
});
test('independent numbered prices preserve partial sale status', () => {
  const r = parse('[賣/台北] CPU 主機板', '◎硬體型號：\n1.i5-12400F 已售出\n2.華碩 TUF GAMING B550M-PLUS WIFI II 未售\n◎欲售價格：\n1.$4000\n2.$2500\n◎品樣狀況：正常');
  assert.equal(r.items.length, 2); assert.deepEqual(r.items.map(x => x.last_listed_price), [4000, 2500]);
  assert.deepEqual(r.matches.map(x => x.itemStatus), ['sold', 'for_sale']);
  assert.deepEqual(r.items.filter((item, index) => acceptable(item, r.matches[index])).map(item => item.item_no), [1]);
});
test('collector writer skips listings without explicit sold evidence', async () => {
  assert.equal(await saveParsed(null, { parsed: { sale_status: 'for_sale' } }), false);
  assert.equal(await saveParsed(null, { parsed: { sale_status: 'sold' } }), false);
});
test('do not mistake MSRP, bundle total, or ambiguous prices for item prices', () => {
  assert.equal(price('$6000（原價9590）'), 6000);
  assert.equal(price('4000~4500'), null);
  assert.equal(price('$4000 或 $4200'), null);
  const r = parse('[賣/台北] 已售出', '◎硬體型號：i5-12400F + 主機板 B550 合售\n◎欲售價格：$8000');
  assert.equal(r.items[0].price_scope, 'lot_total');
  assert.equal(r.items[0].exclude_reason, 'bundle_total_only');
});
test('only seller reply can establish a sale and actual amount', () => {
  const body = '◎硬體型號：i5-12400F\n◎欲售價格：$4000';
  assert.equal(parse('[賣/台北] CPU', body, push('buyer', '已售出')).matches[0].itemStatus, 'for_sale');
  const r = parse('[賣/台北] CPU', body, push('seller', '以3800元售出'));
  assert.equal(r.items[0].confirmed_sale_price, 3800);
  assert.equal(r.sold_marked_at, '2026-01-02T12:34:00+08:00');
  assert.equal(confirmed('以4000為售價，可議'), null);
});

test('seller replies identify the sold items by number or unique model', () => {
  const body = '◎硬體型號：\n1.Intel i5-12400\n2.Intel i5-12400F\n3.ASUS TUF GAMING B550M-PLUS WIFI II\n◎欲售價格：\n1.3600\n2.3100\n3.2500';
  const numbered = parse('[賣/全國] CPU和主機板', body, push('seller', '13都售出了'));
  assert.deepEqual(numbered.matches.map(match => match.soldEvidence), ['seller_push', null, 'seller_push']);
  const named = parse('[賣/全國] CPU和主機板', body, push('seller', '12400F已售出'));
  assert.deepEqual(named.matches.map(match => match.soldEvidence), [null, 'seller_push', null]);
  const all = parse('[賣/全國] CPU和主機板', body, push('seller', '目前皆已售出。'));
  assert.ok(all.matches.every(match => match.soldEvidence === 'seller_push'));
  for (const text of ['已售出', '2已售出嗎？', '如果2已售出就更新', '12400FS已售出']) {
    assert.ok(parse('[賣/全國] CPU和主機板', body, push('seller', text)).matches.every(match => match.itemStatus === 'for_sale'), text);
  }
});

test('reply evidence does not turn a package price into an individual price', () => {
  const body = '◎硬體型號：\n1.Intel i5-12400 + 主機板 B760\n2.Intel i5-12400F\n◎欲售價格：\n1.6500\n2.3100NTD';
  const r = parse('[賣/全國] CPU與主機板', body, push('seller', '12都售出了'));
  assert.deepEqual(r.items.filter((item, index) => acceptable(item, r.matches[index])).map(item => item.item_no), [2]);
  assert.equal(r.items[1].confirmed_sale_price, null);
  assert.equal(price('一顆1500元'), 1500);
  assert.equal(price('3500,運費買方自付'), 3500);
});

test('PTT reply sweep walks back two Taipei calendar months and resumes', async () => {
  const epoch = value => Date.parse(value) / 1000;
  const dayOne = '2026-12-08T01:00:00.000Z';
  const dayTwo = '2026-12-09T01:00:00.000Z';
  assert.equal(replyLookbackStart(Date.parse(dayOne)), epoch('2026-10-08T01:00:00Z'));
  assert.equal(replyLookbackStart(Date.parse('2027-01-31T01:00:00Z')), epoch('2026-11-30T01:00:00Z'));
  const sqlite = new sqlite3.Database(':memory:');
  const call = (method, sql, params = []) => new Promise((resolve, reject) =>
    sqlite[method](sql, params, (error, result) => error ? reject(error) : resolve(result)));
  const db = { all: (sql, p) => call('all', sql, p), get: (sql, p) => call('get', sql, p), run: (sql, p) => call('run', sql, p) };
  try {
    await db.run('CREATE TABLE used_ptt_state (id INTEGER PRIMARY KEY, reply_sweep_started_at TEXT)');
    await db.run('INSERT INTO used_ptt_state VALUES (1,NULL)');
    await db.run('CREATE TABLE used_ptt_queue (article_id TEXT PRIMARY KEY, posted_epoch INTEGER, observed_at TEXT, result TEXT)');
    for (const [id, posted, observed, result] of [
      ['oldest', '2026-10-10', '2026-12-05', 'review'],
      ['middle', '2026-10-20', '2026-12-05', 'saved'],
      ['newest', '2026-11-25', '2026-12-05', 'no_eligible_sold'],
      ['expired', '2026-10-07', '2026-12-05', 'no_eligible_sold'],
      ['unavailable', '2026-11-26', '2026-12-05', 'unavailable'],
      ['daily', '2026-12-08', '2026-12-08T01:02:00.000Z', 'no_eligible_sold']
    ]) {
      await db.run('INSERT INTO used_ptt_queue VALUES (?,?,?,?)', [id, epoch(posted), observed, result]);
    }
    const seen = [];
    const lookup = at => async row => {
      seen.push(row.article_id);
      await db.run('UPDATE used_ptt_queue SET observed_at=? WHERE article_id=?', [at, row.article_id]);
      return Number(row.article_id === 'middle');
    };
    const first = await recheckSellerReplies(db, lookup(dayOne), dayOne, 1);
    assert.deepEqual(seen, ['newest']);
    assert.equal(first.remaining, 2);
    const second = await recheckSellerReplies(db, lookup(dayTwo), dayTwo, 2);
    assert.deepEqual(seen, ['newest', 'middle', 'oldest']);
    assert.equal(second.sweepStartedAt, dayOne);
    assert.equal(second.saved, 1);
    assert.equal(second.remaining, 0);
    assert.equal((await db.get('SELECT reply_sweep_started_at FROM used_ptt_state')).reply_sweep_started_at, null);
  } finally {
    await new Promise(resolve => sqlite.close(resolve));
  }
});
test('negative and reserved sale language is not sold', () => {
  for (const text of ['尚未售出', '未成交', '換卡售出', '升級售出']) assert.notEqual(status(text), 'sold');
  assert.equal(status('已預訂'), 'reserved');
});
test('RAM kit price stays a kit price', () => {
  const r = parse('[賣/台北] 售出', '◎硬體型號：Kingston KF432C16BBK2/32 DDR4 16GBx2\n◎欲售價格：$1500');
  assert.equal(r.items[0].price_scope, 'kit'); assert.equal(r.items[0].quantity_listed, null);
});
test('want-to-buy posts are excluded', () => {
  assert.equal(parse('[徵/台北] i5-12400F', '◎硬體型號：i5-12400F\n◎欲售價格：4000').parse_status, 'not_a_sale');
});
