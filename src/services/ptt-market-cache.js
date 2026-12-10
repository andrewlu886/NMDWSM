const fs = require('node:fs');
const path = require('node:path');
const { isRecentPttArticle } = require('../../public/market-search-policy');

const DAY_MS = 86_400_000;
const MAX_ENTRIES = 500;

function createDailyPttSearch(search, { now = Date.now, file, errorMessage = error => error.message } = {}) {
  const entries = new Map();
  const pending = new Map();
  if (file) {
    try {
      for (const [key, row] of JSON.parse(fs.readFileSync(file, 'utf8'))) {
        if (row && !row.result?.refreshError && now() - row.checkedAt >= 0 && now() - row.checkedAt < DAY_MS) entries.set(key, row);
      }
    } catch { /* A missing or unreadable cache can be recreated. */ }
  }
  function save(key, row) {
    entries.delete(key);
    entries.set(key, row);
    if (entries.size > MAX_ENTRIES) entries.delete(entries.keys().next().value);
    if (!file) return;
    try {
      fs.mkdirSync(path.dirname(file), { recursive: true });
      const temp = `${file}.${process.pid}.tmp`;
      fs.writeFileSync(temp, JSON.stringify([...entries]), { mode: 0o600 });
      fs.renameSync(temp, file);
    } catch { /* This instance can continue using the in-memory entries. */ }
  }
  return async keyword => {
    const key = keyword.normalize('NFKC').trim().replace(/\s+/g, ' ').toLowerCase();
    const cached = entries.get(key);
    const checkedAt = now();
    let row;
    if (cached && checkedAt >= cached.checkedAt && checkedAt - cached.checkedAt < DAY_MS) row = cached;
    else {
      if (!pending.has(key)) {
        pending.set(key, Promise.resolve().then(async () => {
          // A failed refresh is reported to the requests waiting on it but never saved, so the next search retries
          // instead of showing the error for the rest of the day; the expired entry is never returned either.
          try {
            const updated = { checkedAt, result: await search(key) };
            save(key, updated);
            return updated;
          } catch (error) {
            return { checkedAt, result: { items: [], refreshError: errorMessage(error) || 'PTT 每日更新失敗' } };
          }
        }).finally(() => pending.delete(key)));
      }
      row = await pending.get(key);
    }
    return { ...row.result, checkedAt: row.checkedAt, items: row.result.items.filter(item => isRecentPttArticle(item.url, now())) };
  };
}

module.exports = { DAY_MS, isRecentPttArticle, createDailyPttSearch };
