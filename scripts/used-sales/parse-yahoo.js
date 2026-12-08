// Parser for Yahoo拍賣 search hits (the JSON embedded in the search page) and item pages. A hit is kept only when
// its title names the searched model; whole PCs, laptops and bundles are kept but excluded from unit statistics.
// Platform orders (buy count / sold quantity) are recorded as evidence that the listed price sold at least once;
// the sold price is still the listed price, not a confirmed per-order amount.
const cheerio = require('cheerio');
const { categoryOf, purchaseDate, stripContacts } = require('./parse-coolaler');

const PARSER_VERSION = 'yahoo-rules-2';
const plain = value => String(value || '').normalize('NFKC').replace(/<[^>]+>/g, ' ').replace(/\s+/g, ' ').trim();
const compact = value => plain(value).toUpperCase().replace(/[^A-Z0-9]/g, '');

function termMatches(title, term) {
  // Every model-ish token of the term ('12400F', 'B550', '3060', 'DDR4', '16GB') must appear in the title.
  const tokens = plain(term).toUpperCase().split(/\s+/).map(token => token.replace(/[^A-Z0-9]/g, '')).filter(token => /\d/.test(token));
  const text = compact(title);
  return tokens.length > 0 && tokens.every(token => text.includes(token.replace(/^(?:I[3579]|R[3579])(?=\d)/, '')));
}

function parseHit(hit, { term, category: searched }) {
  const title = plain(hit.ec_title);
  if (!title || !termMatches(title, term)) return null;
  const price = Math.round(Number(hit.ec_buyprice || hit.ec_price || hit.ec_listprice) || 0) || null;
  const description = stripContacts(plain(hit.ec_description)).slice(0, 600);
  const category = categoryOf(title, searched);
  const system = /筆電|筆記型|主機(?!板)|桌機|準系統|整機|電腦組|迷你電腦|mini\s*pc|電腦\s*[(（]|tower|\bsff\b|[^\s/]+\/[^\s/]+\/[^\s/]+/i.test(title);
  const used = /二手|中古|拆機|良品|自用|使用過/.test(title);
  const bundle = /(?<![A-Za-z0-9])[+＋]|[+＋](?=\s*[A-Za-z一-鿿])|套裝|組合/.test(title) && !/\d+\s*g?b?\s*[x×*]\s*\d/i.test(title);
  const isNew = /全新|未拆|未使用|現貨|公司貨/.test(title) && !/二手|中古|拆機|良品/.test(title);
  const orders = Number(hit.ec_buy_count) || 0;
  let exclude = null;
  if (system) exclude = 'whole_system_or_bundle';
  else if (bundle) exclude = 'bundle_total_only';
  else if (!category) exclude = 'category_unclear';
  else if (category !== searched) exclude = category === 'other' ? 'not_target_category' : 'category_mismatch';
  else if (isNew) exclude = 'new_item';
  // Shops mostly list new retail stock; their listings count as used only when the title says so.
  else if (hit.ec_is_store_item && !used) exclude = 'store_listing_not_marked_used';
  else if (price == null) exclude = 'no_price';
  const posted = Number(hit.ec_starttime) ? new Date(Number(hit.ec_starttime) * 1000).toISOString() : null;
  const date = purchaseDate(description);
  const item = {
    item_no: 1, category, model_text: title.slice(0, 200), quantity_listed: null,
    price_scope: system || bundle ? 'lot_total' : /\d+\s*g?b?\s*[x×*]\s*\d|套組|kit/i.test(title) ? 'kit' : 'unit',
    first_observed_price: price, last_listed_price: price, confirmed_sale_price: null,
    price_kind: price == null ? 'none' : orders > 0 ? 'listed_with_platform_orders' : 'listed', negotiable: 0,
    shipping_note: null, condition_text: /二手|中古|拆機|良品/.test(title) ? 'used (title)' : isNew ? 'new (title)' : null,
    warranty_text: (description.match(/[^。;；\n]{0,30}保固[^。;；\n]{0,40}/) || [null])[0],
    purchase_date_text: date.text, purchase_date: date.date, purchase_date_precision: date.precision, purchase_price: null,
    // Condition is known only after the item page; until then nothing is eligible.
    calibration_eligible: 0, exclude_reason: exclude, needs_review: 0,
    evidence_text: `${title.slice(0, 100)} | 價格 ${price} | 購買數 ${orders} | ${description.slice(0, 120)}`
  };
  return {
    title, seller: hit.ec_seller || null, region: hit.ec_location || null, posted_at: posted, post_count: null,
    sale_status: 'for_sale', sale_status_evidence: orders > 0 ? 'live_listing_with_platform_orders' : 'live_listing',
    sold_marked_at: null, sold_time_precision: null, parse_status: 'parsed',
    parse_note: hit.ec_is_store_item ? 'store listing' : null,
    events: [{ post_index: 0, posted_at: posted, by_seller: 1, event_kind: 'listed', amount: price, evidence_text: `價格 ${price}，購買數 ${orders}` }],
    items: [item]
  };
}

// Item page: condition '1' new / '2' used (as read by used-search.js), sold quantity, current status and stock.
function applyItemPage(parsed, html) {
  let item;
  try { item = JSON.parse(cheerio.load(html)('#isoredux-data').text()).item; } catch (_) { return; }
  if (!item) return;
  const row = parsed.items[0];
  const condition = String(item.condition);
  row.condition_text = condition === '2' ? 'used' : condition === '1' ? 'new' : row.condition_text;
  if (condition === '1' && !row.exclude_reason) row.exclude_reason = 'new_item';
  const sold = Number(item.soldQuantity) || 0;
  const stock = Array.isArray(item.models) && item.models.length && item.models.every(model => model.qty != null && Number.isFinite(Number(model.qty)))
    ? item.models.reduce((sum, model) => sum + Number(model.qty), 0) : null;
  row.quantity_listed = Number(item.totalQuantity) || row.quantity_listed;
  if (item.hasMultiplePrice || (item.priceRange && Number(item.priceRange.lowPrice) !== Number(item.priceRange.highPrice))) {
    row.needs_review = 1;
    parsed.parse_status = 'needs_review';
    parsed.parse_note = 'listing has several prices';
  }
  row.calibration_eligible = condition === '2' && !row.exclude_reason && !row.needs_review && row.first_observed_price != null ? 1 : 0;
  parsed.events.push({ post_index: 1, posted_at: null, by_seller: null, event_kind: 'other', amount: sold || null,
    evidence_text: `平台已售數量 ${sold}，剩餘庫存 ${stock ?? '不明'}，狀態 ${item.status}` });
  if (sold > 0 && stock === 0) {
    parsed.sale_status = 'sold';
    parsed.sale_status_evidence = 'platform_sold_out';
    parsed.sold_time_precision = 'unknown';
  }
}

module.exports = { PARSER_VERSION, parseHit, applyItemPage, termMatches };
