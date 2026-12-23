// Archive-side judgment for the used price history (Codex #408, option C; revised after the #416 offline
// comparison as C1 + C2″). It decides, apart from what the market page shows, whether a listing may enter the
// history: its new/used state needs evidence in the item itself, its model and suffix must be the searched one,
// it must be one item at one explicit price, and its price is judged only by enough verified sales of the same
// SKU made before it was seen. Records are keyed by source + listing ID, so re-reading a listing only refreshes
// it. Pure functions: nothing here touches a database, the file system or the network.
const policy = require('../../public/market-search-policy');
const { targetKey, newPriceTable } = require('./price-reference');

const MIN_REFERENCE_SALES = 5;
const HIGH = 1.8;
const LOW = 0.4;
// A used asking price above the site's new price table waits for review; it never proves a price either.
const ABOVE_NEW = 1.2;
// '1、2已售出' once left a price of 2 in the sold data; such a row is no price.
const MIN_REFERENCE_PRICE = 100;

// Evidence about the item itself. Platform names, '量大可優惠', '功能正常' or a lone misspelling decide nothing.
const USED_EVIDENCE = /二手|中古|拆(?:機|下|卡|顯卡)|自用|使用過|用了|升級換下|汰換|換下來|剛買|已過保|(?:保固|保修)(?:至|到)\s*\d|\d{2,4}\s*[年./-]\s*\d{1,2}\s*月?\s*(?:購入|購買|買的|的貨)|\d{2,4}\s*年\s*的貨|購入|[5-9]\d?\s*成新|[九八七]成新|外觀良好|使用痕跡|非全新/;
// Of that evidence, only a described use stands alone ('純遊戲、無挖礦', '正常使用', '升級CPU後換下'); a warranty
// date or '2024年的貨' does not. The seller's own dated purchase ('2025.03.21 原價屋購入') does, except on a
// reseller's listing.
const STRONG_USED = /二手|中古|拆(?:機|下|卡|顯卡)|自用|使用過|用了|升級換下|汰換|換下來|剛買|已過保|[5-9]\d?\s*成新|[九八七]成新|外觀良好|使用痕跡|非全新|正常使用|平時(?:只)?(?:用|拿來)|日常(?:遊戲)?使用|純遊戲|無挖礦|久未(?:玩|使用)|上機(?:使用|中|一週|測試)|燒機測試|因升級|升級(?:顯卡|售出|後|而)|換卡|換下|過保|使用正常|已使用|挖過礦|礦卡|購於|RMA/;
const PURCHASE_EVENT = /(?:\d{4}|1[01]\d)\s*(?:年(?:\s*\d{1,2}\s*月)?|[./-]\s*\d{1,2})(?:\s*[./-]?\s*\d{1,2}\s*日?)?\s*[^\s，,。]{0,10}?(?:購入|購買|買的|入手)/;
// Shops reselling in bulk; their used claims stand only with a judged price.
const RESELLER = /量大|渴優|可開票|工作室|批發|大量現貨|【[^】]*(?:優惠|下殺|爆款|嚴選|供應|特價)[^】]*】/;
// A seller's standing notice ('購買二手零組件需基礎DIY知識') says nothing about this item.
const BOILERPLATE = /購買二手(?:零組件|零件|商品|產品)[^\s，,。!！]*|二手(?:商品|零組件)的?品質[^\s，,。]*/g;
const NEW_EVIDENCE = /全新|新品|未拆封|未拆|未使用/;
// '幾乎全新' describes a used item; '附全新風扇' and '風扇全新' are about something else than the item.
const LIKE_NEW = /非全新|幾乎全新|近全新/g;
const NOT_ABOUT_ITEM = /附(?:贈)?全新[^\s，,。]*|(?:風扇|散熱器|線材|配件|盒裝?)全新/g;
// Denials such as '無維修紀錄' or '無故障' must not read as a repair or a fault.
const DENIED = /(?:無|沒有?|未|非|不是)\s*(?:拆修|維修|故障|損壞|壞|傷痕)(?:紀錄|記錄|過)?/g;
const MIXED = /全新拆機|拆機全新|全新\S{0,4}二手|二手\S{0,4}全新/;
// Not one standalone part at one price.
const NOT_A_PART = /適用|相容|兼容|空盒|外盒|彩盒|整機|主機(?!板)|套裝|半套|全套|合售|一起賣|一起帶|故障|零件機|報廢|不開機|維修|單通道|少核心|壞|傷痕|才能用|角損|缺角|掉件|彎針|斷針|起標|競標|徵|收購|回收|交換|換購|模型|公仔|鑰匙圈|(?<![A-Za-z])(?:ES|QS)(?![A-Za-z])|工程(?:版|樣品)|正顯/;
// Several items behind one price: '另有…', '兩張', '+主機板', '整組不拆賣', or two board brands in a GPU title.
// The total is never split; such a listing waits for review.
const OTHER_ITEMS = /另有|另售|還有|另外有|加購|再送|順便賣/;
const MULTI_UNIT = /(?:兩|二|雙|[2-9])\s*(?:張|顆|片|支)(?![a-z])|(?<![A-Za-z0-9]|twin\s?)[x×*]\s*[2-9](?![0-9A-Za-z])/i;
const BUNDLE = /[+＋&].{0,14}(?:主機板|主板|記憶體|內存|DDR\d|SSD|硬碟|顯卡|顯示卡|CPU|處理器)|(?:主機板|主板|記憶體|DDR\d|處理器|CPU).{0,14}[+＋]|整組|整套|不拆賣|套餐/i;
const BRANDS = [
  ['asus', /華碩|asus|rog|tuf/i], ['msi', /微星|msi/i], ['gigabyte', /技嘉|gigabyte|aorus/i], ['evga', /艾維克|evga/i],
  ['zotac', /索泰|zotac/i], ['inno3d', /映眾|inno3d/i], ['powercolor', /撼訊|powercolor/i], ['sapphire', /藍寶|sapphire/i],
  ['colorful', /七彩虹|colorful/i], ['pny', /麗臺|pny/i], ['galax', /影馳|galax/i], ['asrock', /華擎|asrock/i],
  ['xfx', /訊景|xfx/i], ['manli', /萬麗|manli/i], ['dell', /戴爾|dell/i], ['leadtek', /leadtek/i]
];
// A CPU title about its cooler ('i7-10700 原廠散熱器') sells the cooler; '含原廠風扇' only comes with the CPU.
const COOLER = /散熱器|散熱片|風扇/;
const COOLER_INCLUDED = /(?:附|含|送|贈|帶|加|有)\S{0,6}(?:散熱器|散熱片|風扇)/;
const NOT_MEMORY = /顯示卡|顯卡|(?<![A-Za-z])(?:GT|GTX|RTX)\s?\d{3,4}|(?<![A-Za-z])RX\s?\d{3,4}/i;
const LAPTOP = /筆電|筆記型|筆記本|laptop|notebook|SO-?DIMM/i;
const SERVER_RAM = /伺服器|服務器|\bECC\b|RDIMM|LRDIMM|M321R/i;
const PENDING_SALE = /暫售|保留|預訂|已預定|交易中|部分售出|[0-9]\s*[、,，]\s*[0-9]\s*已售/;
const SOLD = /已售出|已售|售出|已成交|sold/i;
// '未售出' contains '售出'; it is taken out before looking for a sold mark.
const NOT_SOLD = /尚未售出|還沒售出|未售出|未售|unsold|not\s*sold/gi;
const PRICE_RANGE = /\d\s*[~～〜]\s*\d|\d\s*-\s*\d{3,}|起$|起標/;
const FOREIGN = /美金|美元|USD|US\$|人民幣|RMB|CNY|¥|港幣|HKD|日圓|日幣|JPY|歐元|EUR/i;

function textOf(item) {
  return `${item?.name || item?.productName || ''} ${item?.specificationText || ''}`.normalize('NFKC');
}

// 'used' | 'new' | 'pending', with the reason a reviewer can check.
function itemCondition(item) {
  const raw = textOf(item);
  if (MIXED.test(raw)) return { state: 'pending', reason: '新舊混寫' };
  const text = raw.replace(LIKE_NEW, '非全新').replace(NOT_ABOUT_ITEM, '').replace(BOILERPLATE, '');
  const used = USED_EVIDENCE.test(text);
  const fresh = NEW_EVIDENCE.test(text.replace(/非全新/g, ''));
  if (used && fresh) return { state: 'pending', reason: '新舊證據衝突' };
  if (used) {
    const reseller = RESELLER.test(raw);
    if (!STRONG_USED.test(text) && (reseller || !PURCHASE_EVENT.test(text))) return { state: 'pending', reason: '二手證據只有年分、保固或購入日' };
    return { state: 'used', reason: '商品描述有二手證據', reseller };
  }
  if (fresh) return { state: 'new', reason: '商品描述寫全新' };
  return { state: 'pending', reason: '商品描述沒有新舊證據' };
}

// A listing counts as sold only when the seller's title and the platform agree, or a sold-listing platform
// reports it. A title saying sold on a listing the platform shows as for sale is not a listed price either.
function saleState(item) {
  const title = String(item?.name || item?.productName || '');
  if (PENDING_SALE.test(title)) return { state: 'pending', reason: '暫售、保留或部分售出' };
  const notSold = NOT_SOLD.test(title);
  NOT_SOLD.lastIndex = 0;
  const saysSold = SOLD.test(title.replace(NOT_SOLD, ''));
  if (item?.isSold && notSold) return { state: 'pending', reason: '標題寫未售出但平台標已售' };
  if (item?.isSold && (saysSold || /eBay/i.test(item.platform || ''))) return { state: 'sold' };
  if (item?.isSold) return { state: 'pending', reason: '標記已售但沒有賣家或平台證據' };
  if (saysSold) return { state: 'pending', reason: '標題寫售出但平台未標已售' };
  return { state: 'listed' };
}

// One explicit NT$ price. '1,500/2,000' is two prices, not 15002000; a foreign price needs a fresh exchange rate.
function explicitPrice(item) {
  const rawPrice = String(item?.price ?? '');
  if (PRICE_RANGE.test(rawPrice)) return { ok: false, reason: '價格區間或起標價' };
  if (item?.currency === 'USD') {
    const ntd = Number(item.priceNtd);
    if (!(Number(item.exchangeRate) > 0) || !(ntd > 0)) return { ok: false, reason: '外幣價格缺匯率' };
    if (item.exchangeRateStale) return { ok: false, reason: '外幣匯率過期' };
    return { ok: true, price: Math.round(ntd) };
  }
  if (FOREIGN.test(rawPrice) || (item?.currency && !/^(?:TWD|NTD)$/i.test(item.currency))) return { ok: false, reason: '外幣缺可靠換算' };
  const numbers = [...new Set((rawPrice.replace(/(\d),(?=\d{3}\b)/g, '$1').match(/\d+(?:\.\d+)?/g) || []).map(Number))];
  if (numbers.length > 1) return { ok: false, reason: '多個價格' };
  const price = numbers.length ? numbers[0] : Number(item?.priceNtd);
  return price > 0 ? { ok: true, price: Math.round(price) } : { ok: false, reason: '沒有單一明確價格' };
}

// Total capacity of a memory listing; '16G*2' alone is a 32GB kit, '32GB(16GBx1)' contradicts itself.
function ramSpec(text) {
  const spec = policy.intent(text).spec || {};
  const kit = text.match(/(\d{1,3})\s*G(?:B)?\s*[x×*]\s*(\d)/i);
  if (!kit) return { ddr: spec.ddr, totalGb: spec.ramGb, conflict: false };
  const moduleGb = Number(kit[1]);
  const kitGb = moduleGb * Number(kit[2]);
  const stated = spec.ramGb;
  return { ddr: spec.ddr, totalGb: kitGb, conflict: Boolean(stated && stated !== kitGb && stated !== moduleGb) };
}

const chipsetCore = chipset => String(chipset || '').toUpperCase().replace(/M$/, '');
const brandsIn = title => BRANDS.filter(([, pattern]) => pattern.test(title)).map(([name]) => name);

// Whether the listing is the searched part: same model and suffix for CPUs/GPUs, same DDR generation and
// capacity for memory, same chipset for motherboards. Accessories, bundles, laptops and server parts fail.
// The returned key names the part itself, so a broad search ('顯示卡', 'DDR5') still files a listing under
// its own model or memory spec, and the keyword never decides what a listing is. `sku` is the exact model
// (the CPU model itself; for boards and cards only what `skuOf` recognises), and `multi` says why several
// items may stand behind the price.
function matchesTarget(item, keyword, { skuOf = null } = {}) {
  const title = String(item?.name || item?.productName || '').normalize('NFKC');
  const target = policy.intent(keyword);
  if (NOT_A_PART.test(title.replace(DENIED, ''))) return { ok: false, reason: '不是單一零件（適用、合售、故障、空盒等）' };
  const models = policy.models(title);
  const chipsetsInTitle = [...new Set((title.match(policy.chipsetPattern()) || []).map(chipsetCore))];
  if (target.category === 'part_ram') {
    if (LAPTOP.test(title) && !LAPTOP.test(keyword)) return { ok: false, reason: '筆電記憶體' };
    if (SERVER_RAM.test(title) && !SERVER_RAM.test(keyword)) return { ok: false, reason: '伺服器記憶體' };
    if (models.length || chipsetsInTitle.length) return { ok: false, pending: true, reason: '同篇多件或多個型號' };
    if (NOT_MEMORY.test(title)) return { ok: false, reason: '不是記憶體' };
    const want = target.spec || {};
    const got = ramSpec(title);
    if (got.conflict) return { ok: false, reason: '容量與條數規格矛盾' };
    if (!got.ddr || !got.totalGb) return { ok: false, reason: '記憶體規格不完整' };
    if (want.ddr && got.ddr !== want.ddr) return { ok: false, reason: 'DDR 代數不符' };
    if (want.ramGb && got.totalGb !== want.ramGb) return { ok: false, reason: '容量不符' };
    const multi = OTHER_ITEMS.test(title) ? '同篇另有其他品項' : null;
    return { ok: true, key: `ddr${got.ddr}-${got.totalGb}gb`, category: 'ram', ...(multi && { multi }) };
  }
  if (LAPTOP.test(title)) return { ok: false, reason: '筆電' };
  if (target.category === 'part_motherboard') {
    if (models.length) return { ok: false, pending: true, reason: '同篇多件或多個型號' };
    if (chipsetsInTitle.length !== 1 || (target.spec?.chipset && chipsetsInTitle[0] !== chipsetCore(target.spec.chipset))) {
      return { ok: false, reason: '晶片組不符' };
    }
    const sku = skuOf ? skuOf(title, 'motherboard') : null;
    const multi = OTHER_ITEMS.test(title) || MULTI_UNIT.test(title) ? '同篇另有其他品項或多件共一價' : null;
    return { ok: true, key: chipsetsInTitle[0].toLowerCase(), category: 'motherboard', ...(sku && { sku }), ...(multi && { multi }) };
  }
  if (!['part_cpu', 'part_gpu'].includes(target.category)) return { ok: false, reason: '關鍵字不是單一型號或零件類別' };
  const found = [...new Set(models.filter(model => model.category === target.category).map(model => model.model))];
  // A category search ('顯示卡') files the one model the title names; a model search must find that model.
  const key = target.kind === 'category' ? (found.length === 1 ? found[0] : null) : targetKey(keyword);
  if (!key) return { ok: false, reason: target.kind === 'category' ? '標題沒有單一型號' : '關鍵字不是單一型號' };
  if (target.category === 'part_cpu' && COOLER.test(title) && !COOLER_INCLUDED.test(title)) return { ok: false, reason: '單賣散熱器' };
  // CPU titles often drop the series: '7800x3d' for ryzen77800x3d, '13600K' for i513600k.
  const bare = target.category === 'part_cpu' && key.replace(/^(?:ryzen[3579]|i[3579]|ultra[579])/, '').match(/^(\d{3,5})([a-z0-9]*)$/);
  const barePattern = bare && new RegExp(`(?<![0-9a-z])${bare[1]}${bare[2] ? `[\\s-]?${bare[2]}` : ''}(?![0-9a-z])`, 'i');
  if (!found.length && barePattern && barePattern.test(title)) {
    found.push(key);
    models.push({ category: target.category, model: key, raw: bare[0] });
  }
  if (!found.includes(key)) return { ok: false, reason: '型號或尾碼不符' };
  // Another part in the same title ('7800x3d b650e', 'i5 + RTX 4060') means several items behind one price.
  const otherPart = models.some(model => model.category !== target.category) || chipsetsInTitle.length > 0;
  if (found.length > 1 || otherPart) return { ok: false, pending: true, reason: '同篇多件或多個型號' };
  const multi = (target.category === 'part_gpu' && brandsIn(title).length > 1) || OTHER_ITEMS.test(title) || MULTI_UNIT.test(title) || BUNDLE.test(title)
    ? '同篇多件、多品牌同晶片或多件共一價' : null;
  const sku = target.category === 'part_cpu' ? key : (skuOf ? skuOf(title, 'gpu') : null);
  return {
    ok: true, key, category: target.category === 'part_cpu' ? 'cpu' : 'gpu', ...(sku && { sku }), ...(multi && { multi }),
    numbers: models.map(model => (model.raw.match(/\d{3,5}/) || [])[0]).filter(Boolean)
  };
}

const medianOf = prices => {
  const sorted = [...prices].sort((a, b) => a - b);
  const middle = Math.floor(sorted.length / 2);
  return sorted.length % 2 ? sorted[middle] : Math.round((sorted[middle - 1] + sorted[middle]) / 2);
};

// Price references from verified sold rows ({ category, canonical, price, postedAt, url, entity }), read by the
// caller from the sold database. `sku` holds the exact model; `series` the chip, CPU model or chipset.
function buildReferenceIndex(rows = []) {
  const sku = new Map();
  const series = new Map();
  const meta = { rows: rows.length, used: 0, noDate: 0, belowMinimum: 0 };
  const add = (map, key, row) => key && map.set(key, [...(map.get(key) || []), row]);
  for (const row of rows) {
    if (!row.postedAt || !Number.isFinite(Date.parse(row.postedAt))) { meta.noDate++; continue; }
    if (!(row.price >= MIN_REFERENCE_PRICE)) { meta.belowMinimum++; continue; }
    const entry = { price: row.price, postedAt: row.postedAt, url: row.url, entity: row.entity || row.url };
    if (row.category === 'cpu' || row.category === 'gpu') {
      const model = policy.models(row.canonical)[0]?.model;
      add(series, model, entry);
      add(sku, row.category === 'cpu' ? model : row.canonical, entry);
    } else if (row.category === 'motherboard') {
      const chip = (String(row.canonical).toUpperCase().match(policy.chipsetPattern()) || [])[0];
      add(series, chip && chipsetCore(chip).toLowerCase(), entry);
      add(sku, row.canonical, entry);
    } else continue;
    meta.used++;
  }
  return { sku, series, meta };
}

// Sales seen before `observedAt`, apart from the listing itself, one per listing entity (a repost counts once).
function historyRefs(references, field, key, observedAt, selfUrl) {
  if (!references?.[field] || !key) return null;
  const at = Date.parse(observedAt);
  const byEntity = new Map();
  for (const row of references[field].get(key) || []) {
    if (Date.parse(row.postedAt) < at && row.url !== selfUrl) byEntity.set(row.entity, row);
  }
  const prices = [...byEntity.values()].map(row => row.price);
  return prices.length ? { median: medianOf(prices), count: prices.length } : { median: null, count: 0 };
}

// Only enough earlier sales of the same SKU may judge a price. A series median (all RTX 4060 cards, every B650
// board) only flags an outlier; without references the price is kept but marked unjudged.
function priceCheck(price, target, references, { observedAt, url } = {}, newPrices = newPriceTable()) {
  const sku = historyRefs(references, 'sku', target.sku, observedAt, url);
  const series = historyRefs(references, 'series', target.key, observedAt, url);
  const far = ref => ref && ref.count >= MIN_REFERENCE_SALES && (price > ref.median * HIGH || price < ref.median * LOW);
  if (far(sku)) return { ok: false, pending: true, reason: `價格離同款已售中位 ${sku.median}（${sku.count} 筆）過遠` };
  if (far(series)) return { ok: false, pending: true, reason: `價格離同系列已售中位 ${series.median}（${series.count} 筆）過遠（只作異常提示）` };
  const newPrice = target.key && newPrices.get(target.key);
  if (newPrice && price > newPrice * ABOVE_NEW) return { ok: false, pending: true, reason: `二手價高於新品參考價 ${newPrice}` };
  if (sku && sku.count >= MIN_REFERENCE_SALES) return { ok: true, judged: true };
  return { ok: true, judged: false };
}

// Source + listing ID; keyword, price and search mode are not part of it.
function listingIdentity(item) {
  const url = String(item?.url || '');
  const patterns = [
    ['ruten', /ruten\.com\.tw\/item\/(?:show\?|)(\d{8,})/],
    ['yahoo-auction', /tw\.bid\.yahoo\.com\/item\/(\d+)/],
    ['carousell', /carousell\.com\/p\/(?:[^/?#]*-)?(\d+)\/?(?:[?#]|$)/],
    ['ptt', /ptt\.cc\/bbs\/[^/]+\/(M\.\d+\.A\.[0-9A-F]+)/i],
    ['mobile01', /mobile01\.com\/.*[?&](?:t|id)=(\d+)/],
    ['ebay', /ebay\.[a-z.]+\/itm\/(?:[^/?#]*\/)?(\d+)/],
    ['coolaler', /coolaler\.com\/threads\/(?:[^/?#]*\.)?(\d+)\/?(?:[?#]|$)/]
  ];
  for (const [source, pattern] of patterns) {
    const match = url.match(pattern);
    if (match) return `${source}:${match[1]}`;
  }
  if (!url) return null;
  try {
    const parsed = new URL(url);
    for (const name of [...parsed.searchParams.keys()]) if (/^(?:utm_|fbclid$|gclid$)/.test(name)) parsed.searchParams.delete(name);
    parsed.hash = '';
    return `url:${parsed.href}`;
  } catch {
    return `url:${url.split('#')[0]}`;
  }
}

// 'store' | 'pending' | 'reject' for one listing found by `keyword`, seen at `observedAt`. `tier` reports how far
// it got: 'candidate' passed every gate but the price, 'qualified' is stored unjudged, 'stats' is stored with a
// price judged by same-SKU sales and may enter the figures.
function judgeListing(item, keyword, { references = null, observedAt = new Date().toISOString(), skuOf = null } = {}) {
  const listing = listingIdentity(item);
  if (!listing) return { decision: 'reject', tier: 'reject', reason: '沒有刊登網址' };
  // A forum post can hold several items; the item number, when the source gives one, is part of the key.
  const identity = item?.itemNo ? `${listing}#${item.itemNo}` : listing;
  const refuse = reason => ({ decision: 'reject', tier: 'reject', reason, identity });
  const wait = (reason, tier = 'pending') => ({ decision: 'pending', tier, reason, identity });
  const target = matchesTarget(item, keyword, { skuOf });
  if (!target.ok) return target.pending ? wait(target.reason) : refuse(target.reason);
  const price = explicitPrice(item);
  if (!price.ok) return refuse(price.reason);
  // '已售 4060' must not turn the model number into a price.
  if ((target.numbers || []).includes(String(price.price))) return refuse('價格與型號數字相同');
  const condition = itemCondition(item);
  if (condition.state === 'new') return refuse(condition.reason);
  if (condition.state !== 'used') return wait(condition.reason);
  // Checked after the new/used gate, so a new item is still refused as new.
  if (target.multi) return wait(target.multi);
  const sale = saleState(item);
  if (sale.state === 'pending') return wait(sale.reason);
  const checked = priceCheck(price.price, target, references, { observedAt, url: item.url });
  if (!checked.ok) return wait(checked.reason, 'candidate');
  if (condition.reseller && !checked.judged) return wait('疑似轉賣賣場且價格無法判斷', 'candidate');
  return {
    decision: 'store',
    tier: checked.judged ? 'stats' : 'qualified',
    identity,
    row: {
      identity,
      keyword: String(keyword || '').trim(),
      modelKey: target.key,
      sku: target.sku || null,
      category: target.category,
      platform: String(item.platform || '').trim(),
      productName: String(item.name || item.productName || '').trim(),
      seller: item.seller || null,
      saleState: sale.state,
      listedPrice: price.price,
      confirmedPrice: null,
      priceJudged: checked.judged,
      url: String(item.url || '').trim()
    }
  };
}

// Adds one judged observation to `records` (Map identity → record). A repeat only refreshes lastSeen; a change of
// price, sale state, judgment or status is an event with its time; a later observation that goes to review
// retires the current price; an observation older than the record's lastSeen is ignored.
function recordObservation(records, judged, observedAt) {
  const at = new Date(observedAt).toISOString();
  const { identity, row } = judged;
  if (!identity) return 'skipped';
  const current = records.get(identity);
  const state = row
    ? { status: 'stored', listedPrice: row.listedPrice, saleState: row.saleState, priceJudged: row.priceJudged }
    : { status: 'pending', reason: judged.reason };
  if (!current) {
    if (!row) return 'skipped';
    records.set(identity, { ...row, status: 'stored', keywords: [row.keyword], firstSeen: at, lastSeen: at, events: [{ at, ...state }] });
    return 'inserted';
  }
  if (at < current.lastSeen) return 'stale';
  if (row && !current.keywords.includes(row.keyword)) current.keywords.push(row.keyword);
  const changed = ['status', 'listedPrice', 'saleState', 'priceJudged'].some(name => name in state && state[name] !== current[name]);
  if (changed) current.events.push({ at, ...state });
  if (row) Object.assign(current, { status: 'stored', listedPrice: row.listedPrice, saleState: row.saleState, priceJudged: row.priceJudged, productName: row.productName });
  else current.status = 'pending';
  current.lastSeen = at;
  return changed ? 'changed' : 'touched';
}

// The record as it stood at `at`, replayed from its events.
function stateAt(record, at) {
  let state = null;
  for (const event of record.events || []) if (event.at <= at) state = event;
  return state && { ...record, ...state, lastSeen: state.at };
}

// One last valid observation per listing within [from, to); sold listings leave the listed statistics and
// listings under review count nowhere. `asOf` replays every record to that time, so a later change never rewrites
// an earlier period. Prices no reference could judge are counted apart and left out unless `includeUnjudged`.
function periodSummary(records, { from, to, saleState: state = 'listed', modelKey, includeUnjudged = false, asOf = null } = {}) {
  const inPeriod = [];
  for (const record of records.values()) {
    const view = asOf ? stateAt(record, asOf) : record;
    if (!view || view.status === 'pending' || view.saleState !== state) continue;
    if (modelKey && view.modelKey !== modelKey) continue;
    if ((from && view.lastSeen < from) || (to && view.lastSeen >= to)) continue;
    inPeriod.push(view);
  }
  const unjudged = inPeriod.filter(record => !record.priceJudged).length;
  const prices = inPeriod.filter(record => includeUnjudged || record.priceJudged).map(record => record.listedPrice);
  if (!prices.length) return { count: 0, unjudged };
  const sorted = prices.sort((a, b) => a - b);
  return { count: sorted.length, min: sorted[0], median: medianOf(sorted), max: sorted.at(-1), unjudged };
}

// Character-bigram overlap of two titles (0–1).
function titleSimilarity(a, b) {
  const grams = text => {
    const compact = String(text).toLowerCase().replace(/\s+/g, '');
    const set = new Set();
    for (let i = 0; i < compact.length - 1; i++) set.add(compact.slice(i, i + 2));
    return set;
  };
  const x = grams(a);
  const y = grams(b);
  if (!x.size || !y.size) return 0;
  let common = 0;
  for (const gram of x) if (y.has(gram)) common++;
  return (2 * common) / (x.size + y.size);
}

// Listings are never merged without strong evidence (the same seller ID across sites, the seller naming the
// repost). The same model at the same price on another site, or under a near-identical title, only raises a
// suspected duplicate: the later one is set aside with both links and not counted again. A known different
// seller is a different entity.
function groupEntities(records) {
  const entities = [];
  const suspects = [];
  const stored = [...records.values()].filter(record => record.status !== 'pending')
    .sort((a, b) => a.firstSeen.localeCompare(b.firstSeen) || a.identity.localeCompare(b.identity));
  for (const record of stored) {
    const source = record.identity.split(':')[0];
    const twin = entities.find(entity => entity.modelKey === record.modelKey && entity.listedPrice === record.listedPrice &&
      !(entity.seller && record.seller && entity.seller !== record.seller) &&
      (entity.identity.split(':')[0] !== source || titleSimilarity(entity.productName, record.productName) >= 0.85));
    if (twin) suspects.push({ identity: record.identity, of: twin.identity, urls: [twin.url, record.url], modelKey: record.modelKey, price: record.listedPrice });
    else entities.push(record);
  }
  return { entities, suspects };
}

module.exports = {
  itemCondition, saleState, explicitPrice, matchesTarget, priceCheck, buildReferenceIndex, listingIdentity,
  judgeListing, recordObservation, periodSummary, stateAt, groupEntities, titleSimilarity, MIN_REFERENCE_SALES
};
