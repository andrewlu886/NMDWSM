// Parser for Mobile01 小惡魔市集 commodity pages. The page has structured fields (金額, 商品狀況, 上架日期, 所在地,
// 運送, 庫存); the free-text description only adds purchase date, warranty and per-variant prices, which make the
// item need review. A live listing is 'for_sale'; one that later disappears is not treated as sold.
const cheerio = require('cheerio');
const { amounts, categoryOf, purchaseDate, stripContacts } = require('./parse-coolaler');

const PARSER_VERSION = 'mobile01-rules-3';
const BREADCRUMB_CATEGORY = { '處理器': 'cpu', 'CPU': 'cpu', '主機板': 'motherboard', '記憶體': 'ram', '顯示卡': 'gpu' };

const plain = value => String(value || '').normalize('NFKC').replace(/\s+/g, ' ').trim();

function field($, label) {
  const cell = $('td').filter((_, node) => plain($(node).text()).startsWith(`${label}:`) || plain($(node).text()).startsWith(`${label}：`)).first();
  if (!cell.length) return null;
  const own = plain(cell.text()).replace(new RegExp(`^${label}[:：]\\s*`), '');
  return own || plain(cell.next('td').text()) || null;
}

function parseCommodity(html, { url, listTitle }) {
  const $ = cheerio.load(html);
  const crumbs = $('a').filter((_, node) => /marketcommoditylist\.php\?/.test($(node).attr('href') || '')).map((_, node) => plain($(node).text())).get();
  const breadcrumb = crumbs.find(text => BREADCRUMB_CATEGORY[text]) || null;
  const title = plain(listTitle || $('title').text().replace(/\s*-\s*小惡魔市集.*$/, ''));
  const posted = (plain($('.o-fNotes').filter((_, node) => /上架日期/.test($(node).text())).first().text()).match(/(\d{4}-\d{2}-\d{2})/) || [])[1] || null;
  const priceText = field($, '金額') || '';
  const price = amounts(priceText.replace(/加入購物車.*/, ''))[0] ?? null;
  const condition = field($, '商品狀況');
  const place = field($, '所在地');
  const shipping = field($, '運送');
  const stock = (plain(field($, '數量') || '').match(/庫存\s*(\d+)/) || [])[1];
  // The first active tab (商品資訊) holds the seller's description.
  const description = stripContacts(plain($('.l-tab__container.is-active').first().text()).replace(/https?:\/\/\S+/g, '')
    .replace(/(■|【|- )/g, '\n$1'));
  if (!title || price == null) throw new Error('commodity page has no title or price');

  const category = categoryOf(title, BREADCRUMB_CATEGORY[breadcrumb] ?? null);
  const descriptionPrices = [...new Set(description.split('\n').filter(line => /元|價|【/.test(line)).flatMap(line => amounts(line)))];
  const variants = descriptionPrices.filter(value => value !== price);
  // A whole PC, or parts joined with '+' / '加' / '送' (other than a RAM kit), is a bundle with one total price.
  const system = /主機(?!板)|準系統|整機|桌機|電腦組/.test(title)
    // '+' joins items ('主機板+Intel Q8300'), but not inside a model name such as 'AM3+' or 'DDR3+'.
    || (/(?<![A-Za-z0-9])[+＋]|[+＋](?=\s*[A-Za-z一-鿿])|加(?!購)|(?<!贈)送/.test(title) && !/\d+\s*g?b?\s*[x×*]\s*\d/i.test(title));
  const isNew = /全新|新品/.test(condition || '') || /全新|未拆/.test(title);
  // Sellers often append neighbouring model numbers as search bait ('12600K up to 4.9G 12700 13500').
  const modelTokens = new Set([...title.toUpperCase().matchAll(/(?<![A-Z0-9])\d{4,5}[A-Z]{0,3}(?![A-Z0-9])/g)].map(match => match[0]));
  const baited = category === 'cpu' && modelTokens.size > 1;
  const date = purchaseDate(description);
  const review = variants.length > 0 || Number(stock) > 1 || baited ? 1 : 0;
  let exclude = null;
  if (system) exclude = 'whole_system_or_bundle';
  else if (!category) exclude = 'category_unclear';
  else if (!['cpu', 'gpu', 'ram', 'motherboard'].includes(category)) exclude = 'not_target_category';
  else if (isNew) exclude = 'new_item';
  const item = {
    item_no: 1, category, model_text: title.slice(0, 200), quantity_listed: stock ? Number(stock) : null,
    price_scope: system ? 'lot_total' : /\d+\s*[gG][bB]?\s*[x×*]\s*\d|套組|kit/i.test(title) ? 'kit' : 'unit',
    first_observed_price: price, last_listed_price: price, confirmed_sale_price: null,
    price_kind: /議|談/.test(`${priceText} ${description.slice(0, 400)}`) && !/不議/.test(description) ? 'listed_negotiable' : 'listed',
    negotiable: /議|談/.test(description.slice(0, 400)) && !/不議/.test(description) ? 1 : 0,
    shipping_note: shipping ? shipping.slice(0, 120) : null, condition_text: condition,
    warranty_text: (description.match(/[^。;；\n]{0,30}保固[^。;；\n]{0,40}/) || [null])[0],
    purchase_date_text: date.text, purchase_date: date.date, purchase_date_precision: date.precision, purchase_price: null,
    calibration_eligible: !exclude && !review ? 1 : 0, exclude_reason: exclude, needs_review: review,
    evidence_text: `金額: ${price} | 狀況: ${condition || ''} | ${description.slice(0, 160)}`
  };
  return {
    title, seller: null, region: place, posted_at: posted, post_count: null, sale_status: 'for_sale',
    sale_status_evidence: 'live_listing', sold_marked_at: null, sold_time_precision: null,
    parse_status: review ? 'needs_review' : 'parsed',
    parse_note: [variants.length ? `description lists other prices: ${variants.slice(0, 4).join(', ')}` : null,
      baited ? 'title names several model numbers' : null].filter(Boolean).join('; ') || null,
    events: [{ post_index: 0, posted_at: posted, by_seller: 1, event_kind: 'listed', amount: price, evidence_text: `金額: ${priceText.slice(0, 40)}` }],
    items: [item], url
  };
}

module.exports = { PARSER_VERSION, parseCommodity };
