// Public PTT article parser. Seller-labelled sold is distinct from a stated final transaction amount.
const cheerio = require('cheerio');
const { stripContacts, purchaseDate, categoryOf } = require('./parse-coolaler');
const { matchScope } = require('./ptt-scope');
const PARSER_VERSION = 'ptt-rules-4';
const plain = s => String(s || '').normalize('NFKC').replace(/\r/g, '').trim();
const STATUS = /已售出|已售|已成交|已賣出|售畢|售完|完售|全售出|全部售出|(?:^|[\s([（【])售出(?=$|[\s)\]）】])|\bsold\b/i;
const NEGATION = /尚未售出|尚未成交|尚未售|未售出|未售|未成交|還沒售出|還沒賣出|換卡售出|升級售出/g;
const ALL_SOLD = /全(?:部|數)?(?:已)?售出|全數已售|(?:都|皆)(?:已)?售出|全部成交|售罄|\ball sold\b/i;
const REPLY_SOLD = /已(?:經|在(?:其他|別的)?平台)?(?:售出|售畢|售(?!價)|賣出|賣掉|成交)|售出|售畢|售罄|完售|\bsold\b/i;
const UNCERTAIN_REPLY = /未售|未成交|還沒|預訂|預定|保留|售出(?:前|後|再|才|的話|不退)|等售出|若|如果|請問|[?？]/;
function status(s) {
  const t = plain(s); if (/未售|未成交|尚未售|還沒售/.test(t)) return 'for_sale';
  if (/預訂|預定|已訂|保留|交易中|pending|reserved/i.test(t)) return 'reserved';
  if (/撤售|停售|不賣了|取消販售/.test(t)) return 'withdrawn';
  if (STATUS.test(t.replace(NEGATION, '')) || /以\s*(?:NT\$?|\$)?[\d,]+\s*元?\s*(?:售出|成交|賣出)/.test(t)) return 'sold';
  return 'for_sale';
}
function sections(body) {
  const labels = { name: '硬體型號|商品名稱|物品名稱|產品名稱|品名', price: '欲售價格|售價|價格',
    condition: '品樣狀況|商品狀況|使用狀況|物品狀況', warranty: '保固證明|保固期|保固狀況|保固',
    purchase: '購買日期|購入日期', shipping: '交易方式|寄送方式|運送方式', region: '交易地區|交易地點',
    contact: '聯絡方式', photos: '實物照片|商品照片|照片' };
  const re = new RegExp(`(?:^|\\n)[ \\t]*(?:[◎○●◆◇■□]\\s*)?(${Object.values(labels).join('|')})\\s*[:：]`, 'g');
  const marks = [...body.matchAll(re)]; const out = {};
  marks.forEach((m, i) => { const k = Object.keys(labels).find(key => new RegExp(`^(?:${labels[key]})$`).test(m[1])); out[k] = body.slice(m.index + m[0].length, marks[i + 1]?.index ?? body.length).trim(); });
  return out;
}
function blocks(text) {
  const lines = plain(text).split('\n').map(s => s.trim()).filter(Boolean), out = [];
  for (const line of lines) {
    const m = line.match(/^(?:[([]?(\d{1,2}|[A-H])[)\].、:]\s*|([A-H])\s*[:：]\s*)(.*)$/i);
    if (m) out.push({ key: String(m[1] || m[2]).toUpperCase(), text: m[3] });
    else if (out.length) out[out.length - 1].text += '\n' + line;
    else out.push({ key: null, text: line });
  }
  return out;
}
function price(text) {
  const t = plain(text).split(/[（(]/)[0].trim().replace(/^(?:每顆|單顆|一顆)\s*/, '');
  if (!t || /面議|另議|私訊報價|起標|競標|\d\s*[~～]\s*\d/.test(t)) return null;
  const explicit = [...t.matchAll(/(?:NT\$?|NTD|TWD|\$|售價\s*[:：]?|價格\s*[:：]?)\s*(\d{1,3}(?:,\d{3})+|\d{1,6})(?!\d)/gi)];
  if (explicit.length === 1) return Number(explicit[0][1].replace(/,/g, '')) || null;
  const bare = t.match(/^(\d{1,3}(?:,\d{3})+|\d{1,6})(?:\s*(?:元|NTD\b|TWD\b|含運|不含運|可議|不議|面交|已售|售出|成交|[,]?\s*運費|$))/i);
  return bare ? Number(bare[1].replace(/,/g, '')) || null : null;
}
function confirmed(text) {
  const t = plain(text);
  const m = t.match(/以\s*(?:NT\$?|\$)?\s*(\d{1,3}(?:,\d{3})+|\d{2,6})\s*元?\s*(?:售出|成交|賣出)/)
    || t.match(/(?:實際)?成交價(?:格)?\s*[:：]?\s*(?:NT\$?|\$)?\s*(\d{1,3}(?:,\d{3})+|\d{2,6})/);
  return m ? Number(m[1].replace(/,/g, '')) : null;
}
function isBundle(modelText, priceText, title, category) {
  const model = plain(modelText).replace(/\([^)]*\)/g, '');
  const priceLabel = plain(priceText).split('\n')[0];
  if (/半套|整機|準系統|整套|組合價|合售|綁售|不拆賣|不拆售|不分售/.test(model + ' ' + priceLabel + ' ' + title)) return true;
  const cpuLine = /(?:\bI[3579][- ]*\d{4,5}|\b(?:AMD|INTEL|RYZEN|R[3579][- ])\s*\d{4}|\b\d{4,5}[A-Z0-9]*\b有內顯|\bCPU\b|處理器)/i;
  const boardLine = /(?<![A-Z0-9])[ABHQXZ][2-9]\d{2}[A-Z]?(?![0-9])|主機板|主板/i;
  const gpuLine = /(?:RTX|GTX|RADEON|GEFORCE)\s*[- ]?\d{3,4}|顯示卡|顯卡/i;
  const ramLine = /(?:記憶體|\bDDR[345]\b.*\d+\s*G(?:B)?\b)/i;
  const signals = { cpu: cpuLine.test(model), motherboard: boardLine.test(model), gpu: gpuLine.test(model), ram: ramLine.test(model) };
  return Object.entries(signals).some(([kind, present]) => kind !== category && present);
}

function replyItems(text, names, scope) {
  if (UNCERTAIN_REPLY.test(text) || /部分|有些|其一/.test(text)) return [];
  const marker = REPLY_SOLD.exec(text);
  if (!marker) return [];
  const prefix = text.slice(0, marker.index).trim();
  if (/^(?:目前\s*)?(?:全(?:部|數)?|都|皆|all)?$/i.test(prefix) && (names.length === 1 || ALL_SOLD.test(text))) return names;
  if (/^以\s*(?:NT\$?|\$)?\s*[\d,]+\s*元?$/i.test(prefix)) return names.length === 1 ? names : [];

  const reference = prefix.replace(/(?:都|皆)\s*$/, '').trim();
  const keys = reference.toUpperCase().replace(/[#第項()[\]]/g, '').split(/[、,+.\s]+/).filter(Boolean);
  const numbered = keys.length === 1 && /^[1-9]{2,9}$/.test(keys[0]) && /(?:都|皆)\s*$/.test(prefix) &&
    !names.some(name => name.key === keys[0]) ? [...keys[0]] : keys;
  if (numbered.length && numbered.every(key => /^[1-9]\d?$|^[A-H]$/.test(key) && names.filter(name => name.key === key).length === 1)) {
    return names.filter(name => numbered.includes(name.key));
  }

  const references = [reference, ...reference.split(/[、,+.\s]+/)];
  const matched = references.map(value => matchScope(value, scope)).filter(value => value.level === 'exact_alias');
  return names.filter(name => name.scopeMatch.level === 'exact_alias' &&
    matched.some(value => value.matches[0].key === name.scopeMatch.matches[0].key) &&
    names.filter(other => other.scopeMatch.level === 'exact_alias' && other.scopeMatch.matches[0].key === name.scopeMatch.matches[0].key).length === 1);
}

function replyTime(text, postedAt, observedAt) {
  const match = text.match(/(\d{2})\/(\d{2})\s+(\d{2}):(\d{2})/);
  if (!match || !postedAt) return null;
  const localYear = value => new Date(Date.parse(value) + 8 * 3600_000).getUTCFullYear();
  const dates = [];
  for (let year = localYear(postedAt); year <= localYear(observedAt); year++) {
    const value = `${year}-${match[1]}-${match[2]}T${match[3]}:${match[4]}:00+08:00`;
    if (Date.parse(value) >= Date.parse(postedAt) && Date.parse(value) <= Date.parse(observedAt)) dates.push(value);
  }
  return dates.length === 1 ? dates[0] : null;
}

function parsePtt(html, { url, scope, observedAt = new Date().toISOString() }) {
  const $ = cheerio.load(html), main = $('#main-content'); if (!main.length) throw new Error('No PTT article body');
  const meta = {};
  main.find('.article-metaline').each((_, n) => { meta[plain($(n).find('.article-meta-tag').text())] = plain($(n).find('.article-meta-value').text()); });
  const title = meta['標題'] || $('title').text().replace(/ - 看板.*$/, '');
  const seller = (meta['作者'] || '').split(/[ (]/)[0] || null;
  const epoch = Number((url.match(/M\.(\d+)/) || [])[1]);
  const postedAt = Number.isFinite(epoch) ? new Date(epoch * 1000).toISOString() : null;
  const pushes = main.find('.push').map((i, n) => ({ index: i + 1, author: plain($(n).find('.push-userid').text()),
    text: plain($(n).find('.push-content').text()).replace(/^:\s*/, ''), date: plain($(n).find('.push-ipdatetime').text()) })).get();
  const bodyNode = main.clone(); bodyNode.find('.push,.article-metaline,.article-metaline-right,.f2,script').remove();
  const body = plain(bodyNode.text()).split(/\n--\s*\n/)[0]
    .replace(/\((?:禁止販售未拆封|沒有明確價格|購買日期、保固有無)[^\n)]*\)?/g, '');
  const part = sections(body);
  const wanted = !/^\s*[\[【](?:賣|售)/.test(title);
  let names = blocks(part.name || title.replace(/^\[[^\]]*\]\s*/, ''));
  const prices = blocks(part.price || '');
  // One unnumbered multiline name with separate named lines is ambiguous unless numbered prices align.
  if (names.length === 1 && names[0].text.includes('\n') && prices.length > 1) {
    const lines = names[0].text.split('\n').filter(Boolean);
    if (lines.length === prices.length) names = lines.map((text, i) => ({ key: prices[i].key, text }));
  }
  for (const name of names) {
    name.modelText = stripContacts(name.text).replace(/https?:\/\/\S+/g, '').trim().slice(0, 500);
    name.scopeMatch = matchScope(name.modelText, scope);
  }
  const top = body.slice(0, Math.max(0, body.indexOf('◎')) || 160);
  const titleStatus = status(title);
  const allSold = ALL_SOLD.test(top) && !/未售|未成交|尚未/.test(top);
  const replies = new Map();
  const saleEvents = [];
  for (const push of pushes.filter(push => seller && push.author === seller)) {
    const targets = replyItems(push.text, names, scope);
    if (!targets.length) continue;
    const event = { post_index: push.index, posted_at: replyTime(push.date, postedAt, observedAt), by_seller: 1,
      event_kind: 'sold_note', amount: targets.length === 1 ? confirmed(push.text) : null,
      evidence_text: stripContacts(push.text).slice(0, 200) };
    saleEvents.push(event);
    for (const target of targets) replies.set(target, event);
  }
  const soldTime = saleEvents.at(-1)?.posted_at ?? null;
  const matches = [], items = [], evidence = [];
  names.forEach((name, index) => {
    const { modelText, scopeMatch } = name;
    if (!modelText) return;
    let pb = name.key ? prices.find(p => p.key === name.key) : names.length === 1 ? prices[0] : null;
    if (!pb && !name.key && names.length === prices.length) pb = prices[index];
    const val = pb ? price(pb.text) : null;
    const local = name.text + '\n' + (pb?.text || '');
    const matched = scopeMatch.level === 'exact_alias' ? scopeMatch.matches[0] : null;
    const category = matched?.category || categoryOf(modelText, null);
    const localSold = status(local) === 'sold';
    const localUnsold = /未售|未成交|尚未售/.test(local);
    const titleFullySold = titleStatus === 'sold' && (names.length === 1 || /全(?:部|數)?(?:已)?售|完售|售完/.test(title)) && !/部分/.test(title);
    const bodySold = names.length === 1 && (status(top) === 'sold' || /^\s*(?:已售出|已售|售出|已成交)[\s!。！]*$/m.test(body));
    const sellerReply = replies.get(name);
    const itemStatus = localUnsold ? 'for_sale' : localSold || allSold || titleFullySold || bodySold || sellerReply ? 'sold' : status(local);
    const bundled = isBundle(modelText, pb?.text, names.length === 1 ? title : '', category);
    const quantityMatch = modelText.match(/(?:數量\s*[:：]?|共)\s*(\d+)\s*[顆張片條組]/);
    const quantity = quantityMatch ? Number(quantityMatch[1]) : null;
    const kit = category === 'ram' && /(?:\d+\s*(?:G|GB)\s*[x×*]\s*\d|\d\s*[x×*]\s*\d+\s*(?:G|GB)|套組|kit)/i.test(modelText);
    let priceScope = bundled || names.length > 1 && !pb ? 'lot_total' : kit ? 'kit' : val ? 'unit' : 'unknown';
    const date = purchaseDate(`${part.purchase || ''} ${part.condition || ''} ${part.warranty || ''}`);
    let reason = wanted ? 'want_to_buy_post' : !matched ? scopeMatch.level === 'ambiguous' ? 'image_scope_ambiguous' : 'outside_image_scope' : priceScope === 'lot_total' ? 'bundle_total_only' : null;
    const condition = [title, name.text, part.condition].join('\n').replace(/非全新|幾乎全新|近全新|非未拆封/g, '');
    if (/未拆封|全新未使用|全新品|(?:^|\n)\s*全新[\s。！!]*(?:\n|$)/.test(condition)) reason = reason || 'new_not_used';
    const finalPrice = itemStatus === 'sold' ? sellerReply?.amount || confirmed(pb?.text || '') : null;
    const negotiable = /可議|小議|可談|可小刀/.test(pb?.text || '') ? 1 : 0;
    const itemNo = index + 1;
    const priced = val || finalPrice;
    if (priceScope === 'unknown' && finalPrice) priceScope = 'unit';
    const soldEvidence = sellerReply ? 'seller_push' : localSold ? 'item_text' : allSold ? 'seller_all_sold' : titleFullySold ? 'title_sold' : bodySold ? 'article_text' : null;
    items.push({ item_no: itemNo, category, model_text: modelText, quantity_listed: quantity,
      price_scope: priceScope, first_observed_price: val, last_listed_price: val, confirmed_sale_price: finalPrice,
      price_kind: val ? negotiable ? 'listed_negotiable' : 'listed' : 'none', negotiable,
      shipping_note: stripContacts([part.shipping, part.region].filter(Boolean).join(' / ')).slice(0, 180) || null,
      condition_text: stripContacts(part.condition || '').slice(0, 500) || null,
      warranty_text: stripContacts(part.warranty || '').slice(0, 500) || null,
      purchase_date_text: date.text, purchase_date: date.date, purchase_date_precision: date.precision, purchase_price: null,
      calibration_eligible: 0, exclude_reason: reason, needs_review: !matched || !priced || priceScope === 'lot_total' || quantity > 1 ? 1 : 0,
      evidence_text: [modelText, stripContacts(pb?.text || ''), sellerReply?.evidence_text, stripContacts(localSold || bodySold || allSold ? top : title)].filter(Boolean).join(' | ').slice(0, 600) });
    matches.push({ itemNo, canonical: matched?.canonical || null, scopeKey: matched?.key || null, matchLevel: scopeMatch.level,
      candidates: scopeMatch.matches.map(m => m.key), itemStatus, soldEvidence: itemStatus === 'sold' ? soldEvidence : null });
    evidence.push({ itemNo, name: modelText, priceText: stripContacts(pb?.text || '').slice(0, 400), status: itemStatus });
  });
  const listingStatus = matches.length && matches.every(m => m.itemStatus === 'sold') ? 'sold' : titleStatus === 'reserved' ? 'reserved' : 'for_sale';
  const sellerText = [top, ...['name','price','condition','warranty','purchase','shipping','region'].map(k => part[k]), ...saleEvents.map(event => event.evidence_text)]
    .map(text => stripContacts(text || '').replace(/https?:\/\/\S+/g, '')).filter(Boolean).join('\n\n').slice(0, 16000);
  return { title: stripContacts(title) || '[賣] 標題含聯絡資訊', seller, seller_text: sellerText, posted_at: postedAt, region: stripContacts(part.region || '').slice(0, 40) || null,
    sale_status: listingStatus, sale_status_evidence: saleEvents.length ? 'seller_push' : titleStatus === 'sold' ? 'title_sold' : 'article_text',
    sold_marked_at: soldTime, sold_time_precision: soldTime ? 'seller_push_time' : 'unknown',
    parse_status: wanted ? 'not_a_sale' : items.some(i => i.needs_review) ? 'needs_review' : 'parsed',
    parse_note: 'Public sale labels and public asking amounts are not independently verified transaction prices.',
    post_count: pushes.length + 1, items, matches, evidence, events: [{ post_index: 0, posted_at: postedAt, by_seller: 1,
      event_kind: 'listed', amount: items.length === 1 ? items[0].first_observed_price : null, evidence_text: stripContacts(title).slice(0, 150) },
      ...saleEvents] };
}
module.exports = { PARSER_VERSION, parsePtt, price, status, sections, blocks, confirmed, isBundle };
