// Shared writer for one parsed listing: upserts the listing, appends an observation, records price events and
// replaces the item rows. first_observed_price keeps the value from the first observation.
const crypto = require('crypto');

const sha256 = value => crypto.createHash('sha256').update(value).digest('hex');
const sellerHash = (key, sourceId, seller) => seller
  ? crypto.createHmac('sha256', key).update(`${sourceId}:${seller}`).digest('hex').slice(0, 24) : null;

// reparse: the same cached page read by a newer parser, so first_observed_price is recomputed too.
async function saveParsed(db, { sourceId, parserVersion, key, runId, listingId, url, html, parsed, error, reparse = false }) {
  if (error || parsed?.sale_status !== 'sold' || !parsed.sale_status_evidence || parsed.parse_status === 'not_a_sale') return false;
  // Items removed from the project (outside the image-folder scope, bundle totals) stay out when a page is re-read.
  const excluded = await db.all('SELECT item_no FROM used_scope_exclusions WHERE source_id = ? AND source_listing_id = ?', [sourceId, listingId])
    .catch(() => []);
  if (excluded.length) {
    const skip = new Set(excluded.map(row => row.item_no));
    parsed = { ...parsed, items: parsed.items.filter(item => !skip.has(item.item_no)) };
    if (!parsed.items.length) return false;
  }
  const now = new Date().toISOString();
  await db.run(`INSERT INTO used_listings (source_id, source_listing_id, url, title, seller_hash, region, posted_at, first_observed_at,
      last_observed_at, sale_status, sale_status_evidence, sold_marked_at, sold_time_precision, parse_status, parse_note, parser_version)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(source_id, source_listing_id) DO UPDATE SET title = excluded.title, last_observed_at = excluded.last_observed_at,
      sale_status = excluded.sale_status, sale_status_evidence = excluded.sale_status_evidence, sold_marked_at = excluded.sold_marked_at,
      sold_time_precision = excluded.sold_time_precision, parse_status = excluded.parse_status, parse_note = excluded.parse_note,
      parser_version = excluded.parser_version`,
  [sourceId, listingId, url, parsed.title, sellerHash(key, sourceId, parsed.seller), parsed.region, parsed.posted_at, now, now,
    parsed.sale_status, parsed.sale_status_evidence, parsed.sold_marked_at, parsed.sold_time_precision, parsed.parse_status,
    parsed.parse_note, parserVersion]);
  const listing = await db.get('SELECT id FROM used_listings WHERE source_id = ? AND source_listing_id = ?', [sourceId, listingId]);
  await db.run(`INSERT INTO used_listing_observations (listing_id, observed_at, run_id, title, sale_status, post_count, content_sha256, parser_version)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)`, [listing.id, now, runId, parsed.title, parsed.sale_status, parsed.post_count ?? null, sha256(html), parserVersion]);
  for (const event of parsed.events || []) {
    await db.run(`INSERT OR REPLACE INTO used_price_events (listing_id, post_index, posted_at, by_seller, event_kind, amount, evidence_text)
      VALUES (?, ?, ?, ?, ?, ?, ?)`, [listing.id, event.post_index, event.posted_at, event.by_seller, event.event_kind, event.amount, event.evidence_text]);
  }
  // A newer parse may split the post into fewer items; drop rows the current parse no longer produces.
  await db.run('DELETE FROM used_sale_items WHERE listing_id = ? AND item_no NOT IN (SELECT value FROM json_each(?))',
    [listing.id, JSON.stringify(parsed.items.map(item => item.item_no))]);
  for (const item of parsed.items) {
    const columns = Object.keys(item);
    await db.run(`INSERT INTO used_sale_items (listing_id, ${columns.join(', ')}, parser_version)
      VALUES (?, ${columns.map(() => '?').join(', ')}, ?)
      ON CONFLICT(listing_id, item_no) DO UPDATE SET ${columns.filter(column => column !== 'item_no' && (reparse || column !== 'first_observed_price'))
        .map(column => `${column} = excluded.${column}`).join(', ')}, parser_version = excluded.parser_version`,
    [listing.id, ...columns.map(column => item[column]), parserVersion]);
  }
  return true;
}

module.exports = { saveParsed, sha256 };
