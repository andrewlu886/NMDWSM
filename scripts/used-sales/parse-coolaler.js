// Rule parser for Coolaler (滄者極限) used-sale threads. It never guesses: an amount it cannot tie to one item is
// kept only as a lot total or marked needs_review, and contact details (phone, LINE, e-mail) are dropped before
// anything is stored.
const cheerio = require('cheerio');

const PARSER_VERSION = 'coolaler-rules-7';

const CONTACT = /聯絡|連絡|電話|手機|line|賴|e-?mail|信箱|私訊|站內信|0\d{1,2}-?\d{6,8}|09\d{2}-?\d{3}-?\d{3}|@[a-z0-9_.]{3,}/i;
const NEGOTIABLE = /可議|小議|議價|可談|面議|可小刀|歡迎出價/;
const LOT = /合售|整組|一組|全部一起|一起賣|打包|不拆售|不分售/;
const OTHER = /散熱|水冷|風扇|機殼|電源|power\s*supply|\bpsu\b|\bssd\b|\bhdd\b|硬碟|nvme|m\.2|螢幕|顯示器|鍵盤|滑鼠|耳機|喇叭|網卡|音效卡|擷取卡|轉接/i;
const CATEGORY_RULES = [
  ['gpu', /\b(?:rtx|gtx|rx|radeon|geforce|arc)\s*-?\s*[a-z]?\d{3,4}|顯示卡|顯卡|\bquadro\b/i],
  ['cpu', /\b(?:i[3579]|ultra\s*(?:[579]\s*)?|xeon|pentium|celeron|athlon|threadripper)[\s-]*[a-z]?\d{3,5}|\bryzen\s*(?:[3579]\s*)?(?:pro\s*)?\d{4}|\br[3579][\s-]\d{4}|\bphenom\b|\bfx-?\d{4}\b|處理器/i],
  ['ram', /\bddr[2345]\b|記憶體|\bdimm\b|\bso-?dimm\b/i],
  ['motherboard', /(?<![a-z0-9])[abhqxzw]\d{3}[a-z]?(?![a-z0-9])|主機板|主板/i]
];
// Leaf forums map to a category; a thread's own text still decides per item.
const FORUM_CATEGORY = { 'INTEL CPU': 'cpu', 'AMD CPU': 'cpu', 'INTEL 主機板': 'motherboard', 'AMD 主機板': 'motherboard',
  '記憶體': 'ram', 'NVIDIA 顯示卡': 'gpu', 'AMD 顯示卡': 'gpu', '套裝搭售': null };

const plain = value => String(value || '').normalize('NFKC').replace(/[ \t ]+/g, ' ').trim();
const amounts = text => [...plain(text).matchAll(/(?<![\d.\/年月-])(\d{1,3}(?:,\d{3})+|\d{3,6})(?![\d.\/%]|\s*(?:mhz|gb|tb|w\b|hz|吋|年|個月|月|天|mm|cm|cl))/gi)]
  .map(match => Number(match[1].replace(/,/g, ''))).filter(value => value >= 100 && value <= 500000);

// A seller bump that restates the asking price ('-200推一下 賣5100元', '賣1萬元', '售:2500元') is a price change too.
// Only one stated price counts; '賣貨便' and '售出' carry no amount and do not match. A model number ('改售9850X3D')
// is not a price, and neither a bundle offer ('合購全收售11000') nor an extra item ('另加賣一片2060 售3000元') is the
// item's own price.
function restatedPrice(text) {
  if (LOT.test(text) || /合購|全收|加賣|另售|另外賣/.test(text)) return null;
  const found = [...plain(text).matchAll(/(?:賣|售價?)\s*[:：]?\s*\$?\s*(\d{1,3}(?:,\d{3})+(?![\d,])|\d{3,6}(?![\dA-Za-z])|\d{1,2}(?:\.\d)?\s*萬)/g)];
  if (found.length !== 1) return null;
  const raw = found[0][1].replace(/,/g, '');
  const value = /萬/.test(raw) ? Math.round(parseFloat(raw) * 10000) : Number(raw);
  return value >= 100 && value <= 500000 ? value : null;
}

const explicitAmounts = text => [...plain(text).matchAll(/(?:\$|NT\$?|售價?|價格?|運價|價|(?<![<>])[=＝])\s*[:：]?\s*(\d{1,3}(?:,\d{3})+|\d{3,6})|(\d{1,3}(?:,\d{3})+|\d{3,6})\s*(?:元|塊)/gi)]
  .map(match => Number((match[1] || match[2]).replace(/,/g, ''))).filter(value => value >= 100 && value <= 500000);

function stripContacts(text) {
  return plain(text).split('\n').map(line => line.trim()).filter(line => line && !CONTACT.test(line)).join('\n');
}

function categoryOf(text, fallback) {
  const hits = CATEGORY_RULES.filter(([, rule]) => rule.test(text)).map(([category]) => category);
  // An accessory word decides only when it comes before any part model ('散熱器 for RTX 4090' is a cooler,
  // 'Phenom II X4 955 附CPU風扇' is a CPU).
  const other = text.search(OTHER);
  if (other >= 0 && !/顯示卡|處理器|主機板|記憶體/.test(text)) {
    const first = Math.min(...CATEGORY_RULES.map(([, rule]) => { const at = text.search(rule); return at < 0 ? Infinity : at; }));
    if (!hits.length || other < first) return 'other';
  }
  if (hits.length === 1) return hits[0];
  if (hits.length > 1 && fallback && hits.includes(fallback)) return fallback;
  return hits.length ? null : fallback ?? null;
}

// '113/10購入' (ROC year), '2024/10 購買', '2025年3月買'. Only year+month or full dates are converted.
function purchaseDate(text) {
  const when = '(20\\d{2}|1[01]\\d)\\s*[\\/.年\\- ]\\s*(\\d{1,2})(?:\\s*[\\/.月-]\\s*(\\d{1,2}))?';
  const match = plain(text).match(new RegExp(`${when}\\s*[日月]?\\s*\\S{0,6}?(?:購入|購買|買的|入手|購於|買入|購)`))
    || plain(text).match(new RegExp(`(?:購買日期|購入日期|購買時間|購於)\\s*[:：]?\\s*${when}`));
  if (!match) return { text: null, date: null, precision: null };
  let year = Number(match[1]);
  if (year < 1000) year += 1911;
  const month = Number(match[2]), day = match[3] ? Number(match[3]) : null;
  if (month < 1 || month > 12 || (day && (day < 1 || day > 31))) return { text: match[0], date: null, precision: null };
  const date = `${year}-${String(month).padStart(2, '0')}${day ? `-${String(day).padStart(2, '0')}` : ''}`;
  return { text: match[0], date, precision: day ? 'day' : 'month' };
}

function purchasePrice(text) {
  const match = plain(text).match(/(?:購入價|購買價|買價|原價|入手價)\s*[:：]?\s*\$?\s*(\d{1,3}(?:,\d{3})+|\d{3,6})/);
  return match ? Number(match[1].replace(/,/g, '')) : null;
}

// Template sections: '1.品名：...', '4.售價：...'. Returns the text after each known label up to the next label.
function sections(body) {
  const labels = { name: '品名|商品名稱|名稱|物品', quantity: '數量', condition: '品相及保固|品相|商品狀況|狀況|保固',
    price: '[A-Za-z]{0,6}售價|價格|價錢|欲售價格', place: '地點|地區|交易地點', method: '交易方式|運送方式|寄送方式',
    accessories: '配件|附件|內容物', purchase: '購買日期|購入日期|購買時間', note: '備註|說明|其他' };
  const out = {};
  const pattern = new RegExp(`(?:^|\\n)\\s*(?:\\d+\\s*[.、)]\\s*)?(${Object.values(labels).join('|')})\\s*[:：]`, 'g');
  const marks = [...body.matchAll(pattern)].map(match => ({ label: match[1], start: match.index, end: match.index + match[0].length }));
  marks.forEach((mark, index) => {
    const key = Object.keys(labels).find(name => new RegExp(`^(?:${labels[name]})$`).test(mark.label));
    // A section also ends at the next numbered line, labelled or not ('5.桃園面交...').
    const text = body.slice(mark.end, marks[index + 1]?.start ?? body.length).split(/\n\s*\d{1,2}\s*[.、)]/)[0].trim();
    if (key && !out[key]) out[key] = text;
  });
  return out;
}

function saleStatusFromTitle(title) {
  if (/未售|未成交|還沒售|尚有|仍有|部分已售/.test(title)) return 'for_sale';
  if (/已售出|已賣出|已成交|^\s*售出(?=\s|\[|【|$)|\[售出\]|【售出】/.test(title)) return 'sold';
  if (/保留|交易中|已訂/.test(title)) return 'reserved';
  if (/下架|取消|撤/.test(title)) return 'withdrawn';
  // \b does not apply after a CJK character, so the bare '售 ' prefix is matched explicitly.
  if (/^\s*售(?=\s|\[|【|$)|\[.{0,4}售\]|【.{0,4}售】/.test(title)) return 'for_sale';
  return 'unknown';
}

function parsePost(post, sellerName, index) {
  const text = stripContacts(post.text);
  const bySeller = post.author === sellerName ? 1 : 0;
  const events = [];
  if (index === 0) {
    const values = amounts(sections(text).price || '');
    events.push({ event_kind: 'listed', amount: values.length === 1 ? values[0] : null, evidence_text: text.slice(0, 300) });
  } else if (bySeller) {
    const values = amounts(text);
    if (!/未售|未成交|還沒售|尚有|仍有/.test(text) && /已售出|售出|已賣|賣掉|已成交|結案/.test(text)) {
      const confirmed = text.match(/(\d{1,3}(?:,\d{3})+|\d{3,6})\s*(?:元)?\s*(?:售出|成交|賣出)/);
      events.push({ event_kind: 'sold_note', amount: confirmed ? Number(confirmed[1].replace(/,/g, '')) : null,
        evidence_text: text.slice(0, 200) });
    } else if (/保留|已訂|交易中|下訂/.test(text)) {
      events.push({ event_kind: 'reserved_note', amount: null, evidence_text: text.slice(0, 200) });
    } else if (/降|改價|調整|特價|優惠|下修|便宜/.test(text) && values.length === 1) {
      events.push({ event_kind: 'price_drop', amount: values[0], evidence_text: text.slice(0, 200) });
    } else if (restatedPrice(text)) {
      events.push({ event_kind: 'price_drop', amount: restatedPrice(text), evidence_text: text.slice(0, 200) });
    }
  }
  return events.map(event => ({ ...event, post_index: index, posted_at: post.time, by_seller: bySeller }));
}

// html: thread page; forumName: leaf forum name for the category fallback.
function parseThread(html, { url, forumName }) {
  const $ = cheerio.load(html);
  const title = plain($('h1.p-title-value').text());
  const posts = $('article.message').map((_, node) => ({
    author: $(node).attr('data-author') || null,
    time: $(node).find('time').first().attr('datetime') || null,
    text: $(node).find('.bbWrapper').first().text().normalize('NFKC').replace(/\r/g, '').replace(/\n\s*\n+/g, '\n')
  })).get();
  return parsePosts(title, posts, { url, forumName });
}

// Shared by every forum source: title plus posts [{ author, time, text }] in thread order.
function parsePosts(title, posts, { url, forumName }) {
  if (!title || !posts.length) throw new Error('thread page has no title or posts');
  const seller = posts[0].author;
  const body = stripContacts(posts[0].text);
  const parts = sections(body);
  const fallback = Object.prototype.hasOwnProperty.call(FORUM_CATEGORY, forumName) ? FORUM_CATEGORY[forumName] : null;
  const events = posts.flatMap((post, index) => parsePost(post, seller, index));
  const status = saleStatusFromTitle(title);
  const soldNote = events.filter(event => event.event_kind === 'sold_note').pop();
  const drops = events.filter(event => event.event_kind === 'price_drop');

  const wanted = /[[【][^\]】]{0,6}(?:徵|收)[\]】]|徵求|收購/.test(title);
  const titleModel = title.replace(/^(?:已售出|售)\s*/, '').replace(/[[【][^\]】]{0,8}[\]】]/g, '').trim();
  if (!parts.price && !wanted) {
    const free = freeFormItems(body, titleModel, fallback);
    // Same rule as template posts: a seller's later price applies only when the post offers one priced item.
    if (free.length === 1 && free[0].first_observed_price != null && drops.length) free[0].last_listed_price = drops[drops.length - 1].amount;
    if (free.length) return finish(free,'free-form post: items and prices tied by line, needs review');
  }
  const nameText = parts.name || titleModel;
  const lines = nameText.split(/\n|\s\+\s?|^\+|＋/).map(line => line.replace(/^[+\-•●◎]\s*/, '').trim()).filter(Boolean);
  const priceText = parts.price || '';
  const priceValues = amounts(priceText);
  const negotiable = NEGOTIABLE.test(priceText) ? 1 : 0;
  const lot = LOT.test(`${priceText} ${parts.quantity || ''}`) && lines.length > 1;
  const quantity = (() => {
    const match = plain(parts.quantity).match(/^(\d{1,3})\s*(?:個|顆|張|片|條|支|組|入|pcs)?/i);
    return match ? Number(match[1]) : (/一組|1組/.test(parts.quantity || '') ? 1 : null);
  })();
  const shipping = [parts.method, parts.place].filter(Boolean).join(' / ').slice(0, 120) || null;
  const items = [];
  let note = null;

  // On item lines only explicitly marked amounts count: a bare 6000 there is usually a model or speed number.
  const linePriced = lines.map(line => ({ line, values: explicitAmounts(line) }));
  const perLine = lines.length > 1 && linePriced.every(entry => entry.values.length === 1);
  lines.forEach((line, index) => {
    const category = categoryOf(line, lines.length === 1 ? fallback : null);
    const date = purchaseDate(line).text ? purchaseDate(line) : purchaseDate(`${parts.purchase || ''} 購入 ${parts.condition || ''} ${title}`);
    let first = null, scope = 'unknown', review = 0, exclude = null;
    if (lines.length === 1) {
      if (priceValues.length === 1) { first = priceValues[0]; scope = /\d+\s*[x×*]\s*\d+\s*g/i.test(line) || /套|kit/i.test(line) ? 'kit' : 'unit'; }
      else if (priceValues.length > 1) { review = 1; note = 'multiple amounts in the price field'; }
    } else if (perLine) {
      first = linePriced[index].values[0]; scope = 'unit'; review = 1;
    } else if (lot || priceValues.length === 1) {
      scope = 'lot_total'; exclude = 'bundle_total_only';
    } else {
      review = 1; note = 'several items without a price per item';
    }
    if (wanted) exclude = 'want_to_buy_post';
    else if (!category) exclude = exclude || 'category_unclear';
    else if (!['cpu', 'gpu', 'ram', 'motherboard'].includes(category)) exclude = exclude || 'not_target_category';
    if (quantity && quantity > 1 && lines.length === 1 && scope === 'unit') { review = 1; note = 'quantity above one: unit vs total price unclear'; }
    if (lines.length === 1 && modelMismatch(titleModel, line)) { review = 1; note = 'title and body name different models'; }
    const last = first == null ? null : (drops.length && lines.length === 1 ? drops[drops.length - 1].amount : first);
    items.push({
      item_no: index + 1, category, model_text: line.slice(0, 200), quantity_listed: lines.length === 1 ? quantity : null,
      price_scope: scope, first_observed_price: first, last_listed_price: last,
      confirmed_sale_price: lines.length === 1 && scope !== 'lot_total' ? soldNote?.amount ?? null : null,
      price_kind: first == null ? 'none' : negotiable ? 'listed_negotiable' : 'listed', negotiable,
      shipping_note: shipping, condition_text: (parts.condition || '').slice(0, 300) || null, warranty_text: null,
      purchase_date_text: date.text, purchase_date: date.date, purchase_date_precision: date.precision,
      purchase_price: lines.length === 1 ? purchasePrice(body) : purchasePrice(line),
      calibration_eligible: !exclude && !review && first != null && scope === 'unit' ? 1 : 0,
      exclude_reason: exclude, needs_review: review, evidence_text: `${line.slice(0, 120)} | 售價: ${priceText.slice(0, 80)}`
    });
  });
  // Warranty usually sits in the 品相及保固 field; keep it as written on every item.
  const warranty = (parts.condition || '').match(/[^，,。\n]*保固[^，,。\n]*/)?.[0] || null;
  for (const item of items) item.warranty_text = warranty;
  return finish(items, note || (!parts.price ? 'no price field' : null));

  function finish(found, parseNote) {
    return {
      title, seller, region: (title.match(/[[【]([^\]】]{1,6}?)售[\]】]/) || [])[1] || (parts.place || '').slice(0, 20) || null,
      posted_at: posts[0].time, post_count: posts.length, sale_status: status,
      sale_status_evidence: status === 'unknown' ? null : soldNote ? 'title_prefix+seller_post' : 'title_prefix',
      sold_marked_at: status === 'sold' ? soldNote?.posted_at ?? null : null,
      sold_time_precision: status === 'sold' ? (soldNote ? 'seller_post_time' : 'title_only') : null,
      parse_status: wanted ? 'not_a_sale' : found.some(item => item.needs_review) || !found.length ? 'needs_review' : 'parsed',
      parse_note: wanted ? 'want-to-buy post in the sale forum' : parseNote, events, items: found, url
    };
  }
}

const modelTokens = text => new Set([...plain(text).toUpperCase().matchAll(/\b\d{3,5}[A-Z0-9]{0,4}\b/g)].map(match => match[0]));

// Model tokens such as 9950X3D vs 9950X: a different suffix between title and body needs a human look.
function modelMismatch(a, b) {
  const left = modelTokens(a), right = modelTokens(b);
  if (!left.size || !right.size) return false;
  return ![...left].some(token => right.has(token));
}

// Posts without the template: each line naming a target part becomes an item; its price is an explicit amount on
// the same line ('4500元: i7-11700') or on a following '售價' line before the next item. Every such item needs review.
function freeFormItems(body, titleModel, fallback) {
  const rows = body.split('\n').map(line => line.trim()).filter(Boolean);
  const items = [];
  for (const line of rows) {
    const category = categoryOf(line, null);
    // A line that is only a price ('售價: 3600', '店到店, 含運價 3600', '$4888') belongs to the item above it.
    const lineAmounts = /售價|價格/.test(line) ? explicitAmounts(line.replace(/^[^:：]*[:：]/, '$')) : explicitAmounts(line);
    const priceLine = lineAmounts.length === 1 && (/售價|價格/.test(line) || !category);
    if (priceLine && items.length && items[items.length - 1].first_observed_price == null) {
      items[items.length - 1].first_observed_price = lineAmounts[0];
      items[items.length - 1].evidence_text += ` | ${line.slice(0, 60)}`;
      continue;
    }
    // An item line names a model (a 3-5 digit token) and is not a labelled detail such as 備註 or 保固.
    if (!category || !['cpu', 'gpu', 'ram', 'motherboard'].includes(category) || line.length > 120) continue;
    if (!/\d{3,5}/.test(line) || /^[\s\-•]*(?:備註|狀況|保固|購買|說明|配件)/.test(line)) continue;
    const values = explicitAmounts(line);
    // Several lines describing the same model ('INTEL CPU: I5-13400F' / '盒裝 I5 13400F 無內顯') are one item.
    const tokens = modelTokens(line);
    const same = items.find(item => item.category === category && [...tokens].some(token => item.tokens.has(token)));
    if (same) {
      if (same.first_observed_price == null && values.length === 1) same.first_observed_price = values[0];
      same.evidence_text += ` | ${line.slice(0, 60)}`;
      continue;
    }
    items.push({ tokens, category, model_text: line.replace(/^[●◎•\-+]\s*/, '').replace(/\d{1,3}(?:,\d{3})+元|\d{3,6}元\s*[:：]?/, '').trim().slice(0, 200),
      first_observed_price: values.length === 1 ? values[0] : null, evidence_text: line.slice(0, 120) });
  }
  if (!items.length && categoryOf(titleModel, fallback)) {
    const values = [...new Set(explicitAmounts(body))];
    items.push({ category: categoryOf(titleModel, fallback), model_text: titleModel.slice(0, 200),
      first_observed_price: values.length === 1 ? values[0] : null, evidence_text: `title: ${titleModel.slice(0, 100)}` });
  }
  const negotiable = NEGOTIABLE.test(body) && !/不議價|不議|恕不議/.test(body) ? 1 : 0;
  const lotOnly = items.length > 1 && items.every(item => item.first_observed_price == null) && explicitAmounts(body).length === 1;
  return items.map((item, index) => {
    const date = purchaseDate(body);
    const exclude = lotOnly ? 'bundle_total_only' : null;
    return { item_no: index + 1, category: item.category, model_text: item.model_text, quantity_listed: null,
      price_scope: lotOnly ? 'lot_total' : item.first_observed_price != null ? 'unit' : 'unknown',
      first_observed_price: lotOnly ? null : item.first_observed_price, last_listed_price: lotOnly ? null : item.first_observed_price,
      confirmed_sale_price: null, price_kind: item.first_observed_price == null || lotOnly ? 'none' : negotiable ? 'listed_negotiable' : 'listed',
      negotiable, shipping_note: null, condition_text: null, warranty_text: (body.match(/[^，,。\n]*保固[^，,。\n]*/) || [null])[0]?.slice(0, 120) ?? null,
      purchase_date_text: date.text, purchase_date: date.date, purchase_date_precision: date.precision, purchase_price: null,
      calibration_eligible: 0, exclude_reason: exclude, needs_review: 1, evidence_text: item.evidence_text };
  });
}

module.exports = { PARSER_VERSION, parseThread, parsePosts, purchaseDate, amounts, stripContacts, categoryOf, saleStatusFromTitle };
