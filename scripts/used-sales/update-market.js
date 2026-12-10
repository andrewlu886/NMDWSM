// Update the public sources already connected to the used-sales database.
const fs = require('node:fs');
const path = require('node:path');
const { spawn } = require('node:child_process');
const { setTimeout: sleep } = require('node:timers/promises');
const { classifyMarket } = require('./classify-market');
const { exportSold } = require('./report');
const { exportPriceSummary } = require('./export-price-summary');
const store = require('./db');

const DIR = path.resolve(__dirname, '../../.cache/used-sales/updates');
const limits = { ptt: 3200, yahoo: 450, coolaler: 180, pcdvd: 130 };
const stamp = new Date().toISOString().replace(/[:.]/g, '-');

function run(script, args, suffix = '') {
  const logPath = path.join(DIR, stamp + '-' + script.replace(/\.js$/, '') + suffix + '.log');
  const log = fs.openSync(logPath, 'wx');
  return new Promise((resolve, reject) => {
    let child;
    try {
      child = spawn(process.execPath, [path.join(__dirname, script), ...args], { stdio: ['ignore', log, log], windowsHide: true, cwd: path.resolve(__dirname, '../..') });
    } finally {
      fs.closeSync(log);
    }
    child.on('error', reject);
    child.on('close', (code, signal) => resolve({ script, code, signal, logPath }));
  });
}

async function runRecoverable(script, args) {
  const first = await run(script, args);
  if (first.code === 0 || ['SIGINT', 'SIGTERM'].includes(first.signal)) return first;
  console.warn(`${script} exited unexpectedly (code=${first.code}, signal=${first.signal}); restarting in 5 minutes`);
  await sleep(5 * 60_000);
  const restarted = await run(script, args, '-restart');
  return { ...restarted, previousAttempt: first };
}

async function main() {
  fs.mkdirSync(DIR, { recursive: true });
  const lockPath = path.join(DIR, 'daily.pid');
  try { fs.writeFileSync(lockPath, String(process.pid), { flag: 'wx' }); }
  catch (error) {
    if (error.code !== 'EEXIST') throw error;
    const pid = Number(fs.readFileSync(lockPath, 'utf8'));
    if (!Number.isSafeInteger(pid) || pid < 1) throw new Error('每日更新鎖格式異常');
    try { process.kill(pid, 0); console.log('已有一批每日更新正在執行'); return; }
    catch (probe) { if (probe.code !== 'ESRCH') throw probe; }
    fs.renameSync(lockPath, lockPath + '.stale-' + stamp);
    fs.writeFileSync(lockPath, String(process.pid), { flag: 'wx' });
  }
  const db = store.open();
  try {
    // Save any current sold records before collectors revisit their public pages.
    const before = await classifyMarket();
    const start = new Date().toISOString();
    const enabled = new Set((await db.all('SELECT id FROM used_sources WHERE enabled=1')).map(row => row.id));
    const ptt = process.argv.includes('--skip-ptt') || !enabled.has('ptt-hardwaresale') ? null :
      run('collect-ptt.js', ['--mode=daily', '--max-requests=' + limits.ptt]);
    const yahoo = process.argv.includes('--skip-yahoo') || !enabled.has('yahoo') ? null :
      runRecoverable('collect-yahoo-market.js', ['--max-requests=' + limits.yahoo]);
    // Each source can back off independently. Forum writes use short SQLite transactions.
    const forums = [
        ['coolaler', 'collect-coolaler.js', ['--since=2025-01-01']],
        ['pcdvd', 'collect-pcdvd.js', ['--since=2025-01-01']]
    ].filter(([source]) => enabled.has(source)).map(([source, script, extra]) =>
      runRecoverable(script, ['--mode=incremental', '--max-requests=' + limits[source], ...extra]));
    const jobs = await Promise.allSettled([ptt, yahoo, ...forums]);
    const after = await classifyMarket();
    const exportedSold = await exportSold(db);
    // The website's precise-search price check reads this summary; the sold database stays local.
    const priceSummary = await exportPriceSummary(db);
    const sourceRuns = await db.all('SELECT id,source_id,mode,status,requests,stop_reason,cursor FROM used_crawl_runs WHERE started_at >= ? ORDER BY id', [start]);
    const summary = { startedAt: start, finishedAt: new Date().toISOString(), before: before.report, after: after.report, exportedSold, priceSummary, jobs, sourceRuns,
      sourceAccess: { mobile01: 'Current collector only reads live listings', carousell: 'robots.txt disallows /search/', ruten: 'robots.txt on rtapi.ruten.com.tw returned HTTP 503 in the access check' } };
    const summaryPath = path.join(DIR, stamp + '-summary.json');
    fs.writeFileSync(summaryPath, JSON.stringify(summary, null, 2), { flag: 'wx' });
    console.log(JSON.stringify({ summaryPath, sourceRuns, after: after.report }, null, 2));
  } finally {
    await db.close();
    fs.unlinkSync(lockPath);
  }
}

main().catch(error => { console.error(error.message); process.exitCode = 1; });
