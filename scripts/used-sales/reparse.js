// Re-run the current parsers over cached thread/commodity pages (no network). Used after a parser change so every
// stored listing reflects one parser version; first_observed_price keeps its first value.
//   node scripts/used-sales/reparse.js
const fs = require('fs');
const path = require('path');
const store = require('./db');
const { hmacKey } = require('./collect-coolaler');
const { saveParsed } = require('./store-listing');
const coolaler = require('./parse-coolaler');
const mobile01 = require('./parse-mobile01');
const pcdvd = require('./parse-pcdvd');
const yahoo = require('./parse-yahoo');

const RAW = path.join(__dirname, '..', '..', '.cache', 'used-sales', 'raw');
const PARSERS = {
  coolaler: { version: coolaler.PARSER_VERSION, parse: (html, meta) => coolaler.parseThread(html, { url: meta.url, forumName: meta.forum }) },
  pcdvd: { version: pcdvd.PARSER_VERSION, parse: (html, meta) => pcdvd.parseThread(html, { url: meta.url, forumName: meta.forum }) },
  mobile01: { version: mobile01.PARSER_VERSION, parse: (html, meta) => mobile01.parseCommodity(html, { url: meta.url, listTitle: meta.listTitle }) }
};

async function main() {
  const db = await store.init();
  const key = hmacKey();
  const counts = {};
  for (const [sourceId, parser] of Object.entries(PARSERS)) {
    const dir = path.join(RAW, sourceId);
    if (!fs.existsSync(dir)) continue;
    for (const file of fs.readdirSync(dir).filter(name => name.endsWith('.html'))) {
      const id = file.replace(/\.html$/, '');
      const metaFile = path.join(dir, `${id}.json`);
      const listing = await db.get('SELECT url FROM used_listings WHERE source_id = ? AND source_listing_id = ?', [sourceId, id]);
      const meta = fs.existsSync(metaFile) ? JSON.parse(fs.readFileSync(metaFile, 'utf8')) : { url: listing?.url };
      if (!meta.url) continue;
      const html = fs.readFileSync(path.join(dir, file), 'utf8');
      let parsed, error;
      try { parsed = parser.parse(html, meta); } catch (caught) { error = caught; }
      await saveParsed(db, { sourceId, parserVersion: parser.version, key, runId: null, listingId: id, url: meta.url, html, parsed, error, reparse: true });
      counts[sourceId] = (counts[sourceId] || 0) + 1;
    }
  }
  // Yahoo keeps the search hit as JSON and, for listings with orders, the item page next to it.
  const yahooDir = path.join(RAW, 'yahoo');
  if (fs.existsSync(yahooDir)) {
    for (const file of fs.readdirSync(yahooDir).filter(name => /^\d+\.json$/.test(name))) {
      const meta = JSON.parse(fs.readFileSync(path.join(yahooDir, file), 'utf8'));
      const parsed = yahoo.parseHit(meta.hit, { term: meta.term, category: meta.category });
      if (!parsed) continue;
      const itemFile = path.join(yahooDir, file.replace(/\.json$/, '.item.html'));
      const html = fs.existsSync(itemFile) ? fs.readFileSync(itemFile, 'utf8') : JSON.stringify(meta.hit);
      if (fs.existsSync(itemFile)) yahoo.applyItemPage(parsed, html);
      await saveParsed(db, { sourceId: 'yahoo', parserVersion: yahoo.PARSER_VERSION, key, runId: null,
        listingId: file.replace(/\.json$/, ''), url: meta.url, html, parsed, reparse: true });
      counts.yahoo = (counts.yahoo || 0) + 1;
    }
  }
  console.log(JSON.stringify({ reparsed: counts }));
  await db.close();
}

main().catch(error => { console.error(error); process.exitCode = 1; });
