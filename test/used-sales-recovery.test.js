const test = require('node:test');
const assert = require('node:assert/strict');
const { CrawlStop, createCrawlRequest, getForumCursor } = require('../scripts/used-sales/crawl-request');

function fixture(responses) {
  let clock = Date.parse('2026-12-09T01:00:00Z');
  let recovery;
  const calls = [];
  const db = {
    exec: async () => {},
    get: async () => recovery,
    run: async (sql, values) => {
      recovery = sql.startsWith('DELETE') ? undefined : { retry_at: values[1], consecutive_failures: values[2] };
    }
  };
  return {
    calls,
    create: overrides => createCrawlRequest({
      db, source: 'test', maxRequests: 10, delay: 5000, now: () => clock,
      wait: async ms => { clock += ms; },
      request: async pathname => {
        calls.push({ pathname, clock });
        const result = responses.shift();
        if (result instanceof Error) throw result;
        return result;
      },
      ...overrides
    })
  };
}

test('timeout and HTTP 525 retry the same page and count every attempt', async () => {
  const { calls, create } = fixture([
    Object.assign(new Error('reset'), { code: 'ECONNRESET' }),
    { status: 525 },
    { status: 200, data: 'public page' }
  ]);
  const client = await create();
  assert.equal(await client.fetch('/thread'), 'public page');
  assert.equal(client.requests, 3);
  assert.deepEqual(calls.map(call => call.pathname), ['/thread', '/thread', '/thread']);
  assert.equal(calls[1].clock - calls[0].clock, 60_000);
  assert.equal(calls[2].clock - calls[1].clock, 120_000);
});

test('an exhausted worker saves Retry-After for its successor', async () => {
  const { calls, create } = fixture([
    { status: 429, headers: { 'retry-after': '1800' } },
    { status: 200, data: 'public page' }
  ]);
  const initial = await create({ maxRunTime: 600_000 });
  await assert.rejects(initial.fetch('/thread'), /resume after/);
  assert.equal(calls.length, 1);
  const resumed = await create();
  assert.equal(await resumed.fetch('/thread'), 'public page');
  assert.equal(calls[1].clock - calls[0].clock, 1_800_000);
});

test('robots exclusion and explicit verification barriers are never retried', async () => {
  const { calls, create } = fixture([{ status: 503, headers: { 'cf-mitigated': 'challenge' } }]);
  const client = await create();
  await assert.rejects(client.fetch('/private', { allowed: () => false }), CrawlStop);
  assert.equal(calls.length, 0);
  await assert.rejects(client.fetch('/thread'), /access restricted/);
  assert.equal(calls.length, 1);
});

test('a forum reopens the incomplete page and a completed sweep starts fresh', async () => {
  let cursor = { scope: '2025', forum: 37, page: 4 };
  const db = { get: async () => ({ cursor: JSON.stringify(cursor) }) };
  assert.deepEqual(await getForumCursor(db, 'pcdvd', 'incremental', '2025'), cursor);
  assert.equal(await getForumCursor(db, 'pcdvd', 'incremental', 'different scope'), null);
  cursor = { scope: '2025', done: true };
  assert.equal(await getForumCursor(db, 'pcdvd', 'incremental', '2025'), null);
});
