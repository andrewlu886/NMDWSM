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
    get recovery() { return recovery; },
    create: overrides => createCrawlRequest({
      db, source: 'test', maxRequests: 10, delay: 5000, now: () => clock, random: () => 0,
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

const reset = () => Object.assign(new Error('reset'), { code: 'ECONNRESET' });

test('a brief reset or HTTP 525 is retried after a few seconds without recording a failure', async () => {
  const fake = fixture([reset(), { status: 525 }, { status: 200, data: 'public page' }]);
  const client = await fake.create();
  assert.equal(await client.fetch('/thread'), 'public page');
  assert.equal(client.requests, 3);
  assert.deepEqual(fake.calls.map(call => call.pathname), ['/thread', '/thread', '/thread']);
  assert.equal(fake.calls[1].clock - fake.calls[0].clock, 5000);
  assert.equal(fake.calls[2].clock - fake.calls[1].clock, 5000);
  assert.equal(fake.recovery, undefined);
});

test('after the site has answered, a page that keeps failing backs off and counts every attempt', async () => {
  const fake = fixture([{ status: 200, data: 'index' }, reset(), reset(), { status: 502 }, { status: 200, data: 'public page' }]);
  const client = await fake.create();
  await client.fetch('/index');
  assert.equal(await client.fetch('/thread'), 'public page');
  assert.equal(client.requests, 5);
  assert.deepEqual(fake.calls.slice(2).map((call, index) => call.clock - fake.calls[index + 1].clock), [5000, 5000, 60_000]);
  assert.equal(fake.recovery, undefined, 'the successful retry clears the saved failure');
});

test('a site that is down on the first page stops the run without counting a failure', async () => {
  const fake = fixture([{ status: 502 }, { status: 502 }, { status: 502 }]);
  const client = await fake.create();
  await assert.rejects(client.fetch('/index'), /site unavailable.*without counting a failure/);
  assert.equal(fake.calls.length, 3);
  assert.equal(fake.recovery, undefined);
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
