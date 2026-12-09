const { setTimeout: sleep } = require('node:timers/promises');

const MINUTE = 60_000;
const TEMPORARY_NETWORK = new Set([
  'ECONNABORTED', 'ECONNRESET', 'ECONNREFUSED', 'ETIMEDOUT', 'EAI_AGAIN',
  'ENOTFOUND', 'EPIPE', 'ENETDOWN', 'ENETUNREACH', 'EHOSTUNREACH'
]);
const CHALLENGE = /^(?:Just a moment|Access Denied)/i;

class CrawlStop extends Error {}

function retryDelay(status, retryAfter, failures, now) {
  const serverTime = typeof retryAfter === 'string' && retryAfter.trim()
    ? (/^\d+$/.test(retryAfter.trim()) ? Number(retryAfter) * 1000 : Date.parse(retryAfter) - now)
    : 0;
  const backoff = MINUTE * Math.min(30, 2 ** Math.min(failures - 1, 5));
  return Math.max(backoff, status === 429 ? 15 * MINUTE : 0, Number.isFinite(serverTime) ? serverTime : 0);
}

async function createCrawlRequest({
  db, source, maxRequests, delay, request, decode = response => String(response.data),
  now = Date.now, wait = sleep, maxRunTime = 2 * 60 * MINUTE
}) {
  await db.exec(`CREATE TABLE IF NOT EXISTS used_crawl_recovery (
    source_id TEXT PRIMARY KEY REFERENCES used_sources(id),
    retry_at INTEGER NOT NULL,
    consecutive_failures INTEGER NOT NULL
  )`);
  const deadline = now() + maxRunTime;
  let requests = 0;
  let lastRequest = -Infinity;
  let recovery = await db.get('SELECT retry_at, consecutive_failures FROM used_crawl_recovery WHERE source_id=?', [source]);

  return {
    get requests() { return requests; },
    async fetch(pathname, { allowed, minDelay = delay, missing = [], onRequest } = {}) {
      if (allowed && !allowed(pathname)) throw new CrawlStop(`robots.txt disallows ${pathname}`);
      while (true) {
        if (requests >= maxRequests) throw new CrawlStop(`request budget ${maxRequests} reached`);
        const next = Math.max(lastRequest + minDelay, recovery?.retry_at || 0, now());
        if (next >= deadline) {
          const resume = recovery ? `; resume after ${new Date(recovery.retry_at).toISOString()}` : '';
          throw new CrawlStop(`run time budget reached on ${pathname}${resume}`);
        }
        if (next > now()) await wait(next - now());
        requests += 1;
        await onRequest?.(requests);
        lastRequest = now();
        let status, retryAfter, errorText;
        try {
          const response = await request(pathname);
          status = response.status;
          const html = status === 200 ? decode(response, pathname) : '';
          const title = html.match(/<title[^>]*>\s*([^<]*)/i)?.[1] || '';
          if ([401, 403].includes(status) || response.headers?.['cf-mitigated'] === 'challenge' ||
              CHALLENGE.test(title) || /cf-challenge|challenge-platform|請先登入|您沒有登入|您沒有權限|You must be logged-in/i.test(html)) {
            throw new CrawlStop(`access restricted on ${pathname} (HTTP ${status})`);
          }
          if (status === 200 || missing.includes(status)) {
            if (recovery) await db.run('DELETE FROM used_crawl_recovery WHERE source_id=?', [source]);
            recovery = null;
            return status === 200 ? html : null;
          }
          if (status !== 408 && status !== 429 && status < 500) throw new CrawlStop(`HTTP ${status} on ${pathname}`);
          retryAfter = response.headers?.['retry-after'];
          errorText = `HTTP ${status}`;
        } catch (error) {
          if (['EACCES', 'EPERM'].includes(error.code)) throw new CrawlStop(`Network access denied on ${pathname} (${error.code})`);
          if (!TEMPORARY_NETWORK.has(error.code)) throw error;
          errorText = error.code;
        }
        const failures = (recovery?.consecutive_failures || 0) + 1;
        const retryAt = now() + retryDelay(status, retryAfter, failures, now());
        recovery = { retry_at: retryAt, consecutive_failures: failures };
        await db.run(`INSERT INTO used_crawl_recovery (source_id,retry_at,consecutive_failures) VALUES (?,?,?)
          ON CONFLICT(source_id) DO UPDATE SET retry_at=excluded.retry_at, consecutive_failures=excluded.consecutive_failures`,
        [source, retryAt, failures]);
        console.warn(`${source}: ${errorText} on ${pathname}; retry after ${new Date(retryAt).toISOString()}`);
      }
    }
  };
}

// Each forum restarts at the last incomplete page. Written sold listings are idempotent by source ID.
async function getForumCursor(db, source, mode, scope) {
  const last = await db.get(`SELECT cursor FROM used_crawl_runs
    WHERE source_id=? AND mode=? AND cursor IS NOT NULL ORDER BY id DESC LIMIT 1`, [source, mode]);
  const cursor = last ? JSON.parse(last.cursor) : null;
  return cursor?.scope === scope && !cursor.done ? cursor : null;
}

module.exports = { CrawlStop, createCrawlRequest, getForumCursor };
