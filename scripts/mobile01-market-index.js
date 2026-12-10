// Build the Mobile01 for-sale candidate index from the four part forums' category tables (list pages only).
// One request at a time with the robots.txt crawl delay (at least 6s), stops on 401/403/429/5xx/challenge/login.
// The sold-price database and its daily update are not touched.
//   node scripts/mobile01-market-index.js [--out=.cache/market/mobile01-index-v1.json] [--max-requests=150] [--delay=6000]
const fs = require('node:fs');
const path = require('node:path');
const { crawlForums, mergeIndex } = require('../src/services/mobile01-index');

const args = Object.fromEntries(process.argv.slice(2).map(arg => arg.replace(/^--/, '').split('=')));
const OUT = path.resolve(args.out || path.join(__dirname, '..', '.cache', 'market', 'mobile01-index-v1.json'));
const MAX_REQUESTS = Number(args['max-requests'] || 150);
const DELAY = Math.max(6000, Number(args.delay || 6000));

async function main() {
  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  const lock = `${OUT}.lock`;
  try { fs.writeFileSync(lock, String(process.pid), { flag: 'wx' }); }
  catch (error) {
    if (error.code !== 'EEXIST') throw error;
    const pid = Number(fs.readFileSync(lock, 'utf8'));
    try { process.kill(pid, 0); console.log('已有一個 Mobile01 索引更新正在執行'); return; }
    catch (probe) { if (probe.code !== 'ESRCH') throw probe; }
    fs.writeFileSync(lock, String(process.pid));
  }
  try {
    let previous = null;
    try { previous = JSON.parse(fs.readFileSync(OUT, 'utf8')); } catch { /* First run, or an unreadable index is rebuilt. */ }
    const result = await crawlForums({ maxRequests: MAX_REQUESTS, delay: DELAY, log: message => console.log(message) });
    const index = mergeIndex(previous, result);
    const temp = `${OUT}.${process.pid}.tmp`;
    fs.writeFileSync(temp, JSON.stringify(index));
    fs.renameSync(temp, OUT);
    console.log(JSON.stringify({ out: OUT, complete: index.complete, requests: index.requests, stopReason: index.stopReason,
      listings: index.listings.length, forums: index.forums }, null, 2));
  } finally {
    fs.rmSync(lock, { force: true });
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
