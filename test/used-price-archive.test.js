const test = require('node:test');
const assert = require('node:assert/strict');
const {
  itemCondition, saleState, explicitPrice, matchesTarget, priceCheck, buildReferenceIndex, listingIdentity, judgeListing,
  recordObservation, periodSummary, groupEntities
} = require('../src/services/used-price-archive');

let nextId = 22600000000000;
const listing = (name, price, extra = {}) => ({ platform: '露天', name, price, url: `https://www.ruten.com.tw/item/show?${nextId++}`, ...extra });
// Verified sales before the listings below were seen: [category, canonical, count, price].
const sales = (specs, postedAt = '2026-06-01T00:00:00.000Z') => specs.flatMap(([category, canonical, count, price], s) =>
  Array.from({ length: count }, (_, i) => ({ category, canonical, price, postedAt, url: `sold:${s}:${i}`, entity: `sold:${s}:${i}` })));
const references = buildReferenceIndex(sales([
  ['gpu', 'RTX 4060', 13, 7800], ['cpu', 'Ryzen 7 7800X3D', 25, 10000], ['cpu', 'i5-13600K', 5, 5500], ['gpu', 'RTX 4070', 1, 15000],
  ['gpu', 'msi rtx4060 8g ventus 2x black oc', 6, 7500]
]));
const judge = (item, keyword, options = {}) => judgeListing(item, keyword, { references, ...options });

// [keyword, seller title, same part?] — model and suffix must both match; the site's parser reads the shorthand.
const modelCases = [
  ['RTX 3060', '技嘉 RTX3060 12G 二手', true], ['RTX 3060', '華碩 RTX 3060 Ti 8G 二手', false],
  ['RTX 3070', 'RTX 3070 Ti 自用', false], ['RTX 3070 Ti', '微星 RTX3070Ti 自用', true],
  ['RTX 3080', 'RTX 3080 Ti 12G 拆機', false], ['RTX 3080 Ti', 'ROG-STRIX-RTX3080TI-O12G 拆機', true],
  ['RTX 3090', 'RTX 3090 Ti 24G 二手', false], ['RTX 3090', 'ZOTAC RTX3090 Trinity 二手', true],
  ['RTX 4060', '華碩 RTX4060 Ti 8G 二手', false], ['RTX 4060', 'MSI RTX 4060 VENTUS 2X 二手', true],
  ['RTX 4070', 'RTX 4070 SUPER 12G 二手', false], ['RTX 4070', 'RTX 4070 Ti 12G 二手', false],
  ['RTX 4070 Super', '技嘉 RTX4070 SUPER WINDFORCE 二手', true], ['RTX 4070 Ti', 'RTX 4070 Ti SUPER 16G 二手', false],
  ['RTX 4070 Ti Super', 'MSI RTX4070TI SUPER 16G 自用', true], ['RTX 4080', 'RTX 4080 SUPER 16G 二手', false],
  ['RTX 4090', 'ASUS TUF RTX4090 24G 二手', true], ['RTX 5060', 'RTX 5060 Ti 16G 二手', false],
  ['RTX 5070', 'RTX 5070 Ti 16G 二手', false], ['RTX 5070 Ti', 'GIGABYTE RTX5070Ti EAGLE 自用', true],
  ['RTX 5080', 'MSI RTX 5080 GAMING TRIO 二手', true], ['RTX 5090', 'RTX 5090 32G 二手', true],
  ['RX 6600', 'RX 6600 XT 8G 二手', false], ['RX 6600 XT', '撼訊 RX6600XT 二手', true],
  ['RX 6700 XT', 'RX 6750 XT 12G 二手', false], ['RX 7900 XT', 'RX 7900 XTX 24G 二手', false],
  ['RX 7900 XTX', '藍寶石 RX7900XTX 二手', true], ['RX 7900 GRE', 'RX 7900 GRE 16G 二手', true],
  ['RX 9060 XT', 'RX 9060 8G 二手', false], ['RX 9070', 'RX 9070 XT 16G 二手', false], ['RX 9070 XT', '撼訊 RX9070XT 二手', true],
  ['i3-12100', 'i3-12100F 二手', false], ['i5-12400F', 'Intel i5-12400F 拆機', true], ['i5-13400F', 'i5 13400F 拆機', true],
  ['i5-13600K', 'i5-13600KF 二手', false], ['i5-13600K', 'I5 13600K 拆機', true], ['i5-14600K', 'i5-14600K 二手', true],
  ['i7-12700K', 'i7-12700KF 二手', false], ['i7-14700', 'i7-14700K 二手', false], ['i7-14700K', 'Intel i7 14700K 自用', true],
  ['i9-13900K', 'i9-13900KS 二手', false], ['i9-14900K', 'i9-14900K 拆機', true],
  ['Ultra 5 245K', 'Ultra 5 245KF 二手', false], ['Ultra 7 265K', 'Core Ultra 7 265K 拆機', true], ['Ultra 9 285K', 'Ultra 9 285K 二手', true],
  ['R5 5600', 'R5 5600X 二手', false], ['R5 7500F', 'AMD R5 7500F 拆機', true], ['R5 7600', 'R5 7600X 二手', false],
  ['R5 9600X', 'Ryzen 5 9600X 二手', true], ['R7 5700X3D', 'R7 5700X 二手', false], ['R7 5800X3D', 'Ryzen 7 5800X3D 二手', true],
  ['Ryzen 7 7800X3D', '銳龍R7 7800X3D 二手', true], ['R7 9800X3D', 'R7 9800X3D 自用', true],
  ['R9 7950X3D', 'R9 7950X 二手', false], ['R9 9950X3D', 'Ryzen 9 9950X3D 二手', true],
  ['DDR5 32GB', '金士頓 DDR5 6000 32GB(16Gx2) 二手', true], ['DDR5 32GB', '芝奇 DDR5 6000 16G*2 拆機', true],
  ['DDR5 32GB', '光威DDR532GB(16GBx1)5200 二手', false], ['DDR5 32GB', 'DDR4 3200 32GB 二手', false],
  ['DDR5 32GB', 'DDR5 5600 16GB 二手', false], ['DDR5 32GB', 'DDR5 32GB SO-DIMM 筆電 二手', false],
  ['DDR5 32GB', '三星 DDR5 32GB RDIMM ECC 二手', false], ['DDR4 16GB', '美光 DDR4 3200 8Gx2 二手', true],
  ['DDR5 64GB', 'G.SKILL DDR5 6000 32Gx2 二手', true],
  ['B760', 'ASUS PRIME B760M-A D4 二手', true], ['B650', 'MSI B650E TOMAHAWK 二手', false], ['Z790', 'MSI PRO Z790-P WIFI 二手', true],
  ['B550', 'TUF GAMING B550M-PLUS WIFI II 二手', true], ['A520', 'B550M 二手', false]
];

test('the archive keeps only the searched model and suffix, memory spec or chipset', () => {
  for (const [keyword, title, expected] of modelCases) {
    assert.equal(matchesTarget({ name: title }, keyword).ok, expected, `${keyword} ← ${title}`);
  }
});

test('accessories, bundles, laptops, faults, empty boxes and want-to-buy posts are not a part', () => {
  for (const title of ['適用巨齒鯊 rtx4060-8g-v2-gaming', '【人氣爆款】適用華/碩 RTX 4060 O8G', 'RTX 4060 空盒', 'i5 13600K + RTX 4060 整機',
    '14400F B760M 海韻750W 半套', 'RTX 4060 故障品', 'i5-13600K 記憶體單通道 少核心', 'i5-13600K 拆機品 角損', 'i5-13600K 彎針',
    '[徵] RTX 4060', 'MSI GE76 RTX 4060 筆電']) {
    assert.equal(matchesTarget({ name: title }, title.includes('13600') ? 'i5-13600K' : 'RTX 4060').ok, false, title);
  }
  // Denials are not faults.
  assert.equal(matchesTarget({ name: 'RTX 4060 二手 無拆修無故障' }, 'RTX 4060').ok, true);
  // A CPU sold with a board has one price for two items: it waits for review.
  assert.deepEqual(matchesTarget({ name: '[賣] 7800x3d b650e ScreenBar Halo' }, 'Ryzen 7 7800X3D'), { ok: false, pending: true, reason: '同篇多件或多個型號' });
  // A shorthand the parser cannot read ('78x3d') is not guessed.
  assert.equal(matchesTarget({ name: '[賣] 78x3d 二手' }, 'Ryzen 7 7800X3D').reason, '型號或尾碼不符');
  // The series may be left out of a CPU title, but not the suffix.
  assert.equal(matchesTarget({ name: '7800X3D 二手 盒裝' }, 'Ryzen 7 7800X3D').ok, true);
  assert.equal(matchesTarget({ name: '13600KF 二手' }, 'i5-13600K').ok, false);
  assert.equal(matchesTarget({ name: '13600K 二手' }, 'i5-13600K').ok, true);
});

test('several items behind one price wait for review; the total is never split', () => {
  for (const [title, keyword] of [['(二手)技嘉RTX3070 GAMING OC-8G，另有MSI RTX 3070 8G', 'RTX 3070'], ['二手 RTX3060 兩張一起', 'RTX 3060'],
    ['二手 技嘉 RTX3060 + 微星 RTX3060', 'RTX 3060'], ['Core i3-3220處理器+華碩P8B75-M主機板+8G記憶體、整組不拆賣 二手', 'i3-3220']]) {
    const judged = judge(listing(title, '9900'), keyword);
    assert.equal(judged.decision, 'pending', title);
    assert.match(judged.reason, /多件/, title);
  }
  // Model names are not quantities, and a new item is still refused as new.
  assert.equal(matchesTarget({ name: '二手 INNO3D RTX3060 TWIN X2' }, 'RTX 3060').multi, undefined);
  assert.equal(matchesTarget({ name: '二手 R7 7800X3D' }, 'Ryzen 7 7800X3D').multi, undefined);
  assert.equal(matchesTarget({ name: '七彩虹RTX4060 剛買2個星期' }, 'RTX 4060').multi, undefined);
  assert.equal(judge(listing('【海外之家】R7 7800X3D 全新散片 兩顆', 14766), 'Ryzen 7 7800X3D').decision, 'reject');
});

test('a listing is filed under its own model or memory spec, even from a broad search', () => {
  assert.deepEqual(matchesTarget({ name: '美光 Crucial 32GB (16GBx2) DDR5-5600 二手' }, 'DDR5'), { ok: true, key: 'ddr5-32gb', category: 'ram' });
  assert.deepEqual(matchesTarget({ name: '芝奇 DDR4 3200 8Gx2 二手' }, 'DDR4 16GB'), { ok: true, key: 'ddr4-16gb', category: 'ram' });
  assert.equal(matchesTarget({ name: 'Samsung DDR5 二手' }, 'DDR5').reason, '記憶體規格不完整');
  // A graphics card with DDR5 video memory is not memory; a CPU+board+RAM set has one price for three parts.
  assert.equal(matchesTarget({ name: 'MSI 二手 N730K-2GD5LP GT730/2G/DDR5 顯示卡' }, 'DDR5').reason, '不是記憶體');
  assert.deepEqual(matchesTarget({ name: '13700K+Z790-I+DDR5 32G' }, 'DDR5'), { ok: false, pending: true, reason: '同篇多件或多個型號' });
  assert.equal(matchesTarget({ name: 'ASUS PRIME B760M-A D4 二手' }, 'B760').key, 'b760');
  assert.equal(matchesTarget({ name: 'i5-13400F + B760M 二手' }, 'B760').pending, true);
  assert.equal(matchesTarget({ name: '技嘉 RTX 4060 二手' }, '顯示卡').key, 'rtx4060');
  assert.equal(matchesTarget({ name: 'RTX 4060 二手' }, 'i7').ok, false);
  // The exact model: a CPU is its own SKU; cards and boards only through the caller's recogniser.
  assert.equal(matchesTarget({ name: 'I5 13600K 拆機' }, 'i5-13600K').sku, 'i513600k');
  assert.equal(matchesTarget({ name: 'MSI RTX 4060 VENTUS 二手' }, 'RTX 4060').sku, undefined);
  assert.equal(matchesTarget({ name: 'MSI RTX 4060 VENTUS 二手' }, 'RTX 4060', { skuOf: () => 'msi rtx4060 ventus' }).sku, 'msi rtx4060 ventus');
});

test('single coolers and engineering samples are not CPUs; a boxed CPU with its fan is', () => {
  assert.equal(matchesTarget({ name: 'Intel i7-10700 原廠銅芯散熱器 LGA1200 二手' }, 'i7-10700').reason, '單賣散熱器');
  assert.equal(matchesTarget({ name: 'i7-10700 盒裝 含原廠風扇 二手' }, 'i7-10700').ok, true);
  assert.equal(matchesTarget({ name: 'i9-12900F ES正顯版 拆機原裝' }, 'i9-12900F').ok, false);
  assert.equal(matchesTarget({ name: 'i9-12900F QS 二手' }, 'i9-12900F').ok, false);
  // Graphics cards keep their fans.
  assert.equal(matchesTarget({ name: 'MSI RTX 4060 雙風扇 二手' }, 'RTX 4060').ok, true);
});

test('new/used needs evidence in the item; platform names, sales talk and dates alone decide nothing', () => {
  const state = (name, specificationText) => itemCondition({ name, specificationText }).state;
  for (const text of ['七彩虹RTX4060 拆顯卡 功能正常', '自用升級換下', '2024.2月購入 保固至2027', '九成新', '外觀良好 面交', '剛買2個星期', '幾乎全新 非全新',
    '二手 附全新風扇', '2025.03.21 原價屋購入,有發票', '保固至2028/3/5 純遊戲、無挖礦', '2023/6/03 PCHOME購入, 盒裝,正常使用', '保固至2027.08.30 升級CPU後換下']) {
    assert.equal(state(text), 'used', text);
  }
  for (const text of ['全新未拆', '全新正品 免費開票', '新品現貨']) assert.equal(state(text), 'new', text);
  for (const text of ['【量大可優惠】RTX4060 功能正常', '英特爾i714700 程瑟85心', 'RTX 4060 電競顯卡 現貨', '附全新風扇', '全新拆機', '二手 全新未拆']) {
    assert.equal(state(text), 'pending', text);
  }
  // A warranty date, '某年的貨' or a reseller's purchase date alone are not enough, nor a seller's standing notice.
  for (const text of ['原廠保固到2028/11/24 品項極新', '【量大渴優會】英特爾i710700【小余腦工作室】2020年的貨', '【小余腦工作室】2023年購入']) {
    assert.equal(itemCondition({ name: text }).reason, '二手證據只有年分、保固或購入日', text);
  }
  assert.equal(state('i3-9100f', '購買二手零組件需基礎DIY知識'), 'pending');
  assert.equal(state('AMD Ryzen 5 5600X', '版友購買二手盒裝過保固'), 'used');
});

test('sold needs the seller and the platform to agree; reserved and partly sold wait', () => {
  assert.equal(saleState({ name: '[賣] RTX 4060 已售出', isSold: true }).state, 'sold');
  assert.equal(saleState({ name: 'RTX 4060', isSold: true, platform: 'eBay (已成交)' }).state, 'sold');
  assert.equal(saleState({ name: 'RTX 4060 暫售', isSold: true }).state, 'pending');
  assert.equal(saleState({ name: '1、2已售出 3 還在', isSold: true }).state, 'pending');
  assert.equal(saleState({ name: 'RTX 4060', isSold: true }).state, 'pending');
  assert.equal(saleState({ name: 'RTX 4060 二手' }).state, 'listed');
  // '未售出' contains '售出'; a sold title on a listing still for sale is neither sold nor a listed price.
  assert.equal(saleState({ name: 'RTX 4060 未售出', isSold: true }).state, 'pending');
  assert.equal(saleState({ name: 'RTX 4060 已售出' }).state, 'pending');
});

test('a price is one explicit NT$ amount; ranges, starting bids, several prices and unreliable currency are refused', () => {
  assert.deepEqual(explicitPrice({ price: 'NT$ 7,800' }), { ok: true, price: 7800 });
  assert.equal(explicitPrice({ price: '7000~8000' }).ok, false);
  assert.equal(explicitPrice({ price: '1元起標' }).ok, false);
  assert.equal(explicitPrice({ price: '1,500/2,000' }).reason, '多個價格');
  assert.equal(explicitPrice({ price: 'RMB 1500' }).reason, '外幣缺可靠換算');
  assert.equal(explicitPrice({ price: '$250', currency: 'USD', priceNtd: 8000 }).ok, false);
  assert.equal(explicitPrice({ price: '$250', currency: 'USD', priceNtd: 8125, exchangeRate: 32.5, exchangeRateStale: true }).reason, '外幣匯率過期');
  assert.deepEqual(explicitPrice({ price: '$250', currency: 'USD', priceNtd: 8125, exchangeRate: 32.5 }), { ok: true, price: 8125 });
});

test('stored, pending and rejected listings; a model number is never read as a price', () => {
  assert.equal(judge(listing('MSI RTX 4060 VENTUS 拆機 功能正常', 7600), 'RTX 4060').decision, 'store');
  // Far from 13 verified sales of the chip: waits for review instead of moving the statistics.
  const high = judge(listing('七彩虹RTX4060 拆顯卡', 17660), 'RTX 4060');
  assert.equal(high.decision, 'pending');
  assert.equal(high.tier, 'candidate');
  assert.match(high.reason, /已售中位 7800/);
  // One sale is too few to judge, so the price is kept but marked unjudged.
  assert.equal(judge(listing('RTX 4070 二手', 36500), 'RTX 4070').row.priceJudged, false);
  // Without enough sales, a used price above the site's new price for the model waits for review.
  assert.match(judge(listing('i7-14700 二手 自用', 23500), 'i7-14700').reason, /高於新品參考價 11800/);
  assert.equal(judge(listing('i7-14700 二手 自用', 9000), 'i7-14700').decision, 'store');
  assert.equal(judge(listing('RTX 4060 全新未拆', 9000), 'RTX 4060').decision, 'reject');
  assert.equal(judge(listing('【量大可優惠】RTX4060 功能正常', 9000), 'RTX 4060').decision, 'pending');
  // A reseller's used claim stands only with a judged price.
  assert.equal(judge(listing('【量大可優惠】RTX4070 拆機', 15000), 'RTX 4070').reason, '疑似轉賣賣場且價格無法判斷');
  assert.equal(judge(listing('[賣] RTX 4060 已售', 4060, { isSold: true }), 'RTX 4060').reason, '價格與型號數字相同');
  const cpu = judge(listing('Ryzen 7 7800X3D 自用', 10500), 'Ryzen 7 7800X3D');
  assert.equal(cpu.row.modelKey, 'ryzen77800x3d');
  assert.equal(cpu.tier, 'stats');
  assert.equal(judge({ name: 'RTX 4060 二手', price: 7000 }, 'RTX 4060').decision, 'reject');
  // A forum post's item number is part of the identity.
  assert.equal(judge({ ...listing('i5-13600K 拆機', 5500), url: 'https://www.ptt.cc/bbs/HardwareSale/M.1741620670.A.E87.html', itemNo: 2 }, 'i5-13600K').identity, 'ptt:M.1741620670.A.E87#2');
});

test('a price is judged only by enough earlier sales of the same SKU; a chip-wide median only flags outliers', () => {
  const target = { key: 'rtx4060', sku: 'msi rtx4060 8g ventus 2x black oc' };
  const at = '2026-12-01T00:00:00.000Z';
  assert.equal(priceCheck(7600, target, references, { observedAt: at }).judged, true);
  assert.equal(priceCheck(7600, { key: 'rtx4060' }, references, { observedAt: at }).judged, false, 'chip median only');
  assert.equal(priceCheck(17000, { key: 'rtx4060' }, references, { observedAt: at }).pending, true);
  assert.equal(priceCheck(7600, target, null, { observedAt: at }).judged, false, 'no references never pass');
  // Sales after the listing was seen, the listing itself and reposts of one entity do not count.
  assert.equal(priceCheck(7600, target, references, { observedAt: '2026-05-01T00:00:00.000Z' }).judged, false);
  const reposted = buildReferenceIndex(sales([['cpu', 'i5-12400', 5, 4000]]).map((row, i) => ({ ...row, entity: i < 2 ? 'same' : row.entity })));
  assert.equal(priceCheck(4000, { key: 'i512400', sku: 'i512400' }, reposted, { observedAt: at }).judged, false);
  const withSelf = buildReferenceIndex(sales([['cpu', 'i5-12400', 5, 4000]]));
  assert.equal(priceCheck(4000, { key: 'i512400', sku: 'i512400' }, withSelf, { observedAt: at, url: 'sold:0:0' }).judged, false);
  // A price parsed from '1、2已售出' and undated rows are no references.
  assert.deepEqual(buildReferenceIndex([{ category: 'cpu', canonical: 'R7-7800X3D', price: 2, postedAt: at }, { category: 'cpu', canonical: 'R7-7800X3D', price: 9000 }]).meta,
    { rows: 2, used: 0, noDate: 1, belowMinimum: 1 });
  const card = judge(listing('MSI RTX 4060 VENTUS 2X BLACK OC 拆機', 7600), 'RTX 4060', { skuOf: () => target.sku });
  assert.equal(card.tier, 'stats');
});

test('listing identity is source plus listing ID, not keyword, price or tracking parameters', () => {
  assert.equal(listingIdentity({ url: 'https://www.ruten.com.tw/item/show?22604073383233' }), 'ruten:22604073383233');
  assert.equal(listingIdentity({ url: 'https://tw.bid.yahoo.com/item/101766940627?utm_source=x' }), 'yahoo-auction:101766940627');
  assert.equal(listingIdentity({ url: 'https://www.ptt.cc/bbs/HardwareSale/M.1741620670.A.E87.html' }), 'ptt:M.1741620670.A.E87');
  assert.equal(listingIdentity({ url: 'https://tw.carousell.com/p/rtx-4060-1234567890/' }), 'carousell:1234567890');
  assert.equal(listingIdentity({ url: 'https://www.mobile01.com/topicdetail.php?f=1&t=7123456' }), 'mobile01:7123456');
  assert.equal(listingIdentity({ url: 'https://www.mobile01.com/marketcommodity.php?id=2332083' }), 'mobile01:2332083');
  assert.equal(listingIdentity({ url: 'https://www.ebay.com/itm/123456789012?hash=abc' }), 'ebay:123456789012');
  assert.equal(listingIdentity({ url: 'https://shop.example/p/1?utm_source=a&id=9' }), 'url:https://shop.example/p/1?id=9');
});

test('the same card on two sites is one suspected duplicate; known different sellers are two entities', () => {
  const t = hour => `2026-12-14T${String(hour).padStart(2, '0')}:00:00.000Z`;
  const records = new Map();
  recordObservation(records, judge({ platform: '旋轉拍賣', name: 'Gigabyte 技嘉 RTX 3060 8G 二手', price: '6550', url: 'https://tw.carousell.com/p/gigabyte-rtx-3060-1468707178/' }, 'RTX 3060'), t(1));
  recordObservation(records, judge({ platform: 'Yahoo 拍賣', name: 'Gigabyte 技嘉 RTX 3060 8G 二手', price: '6550', url: 'https://tw.bid.yahoo.com/item/101767397535' }, 'RTX 3060'), t(2));
  const grouped = groupEntities(records);
  assert.equal(records.size, 2, 'both links are kept');
  assert.equal(grouped.entities.length, 1);
  assert.deepEqual(grouped.suspects.map(suspect => suspect.of), ['carousell:1468707178']);
  const sellers = new Map();
  recordObservation(sellers, judge(listing('二手 RTX3060 12G', 6000, { seller: 'a' }), 'RTX 3060'), t(1));
  recordObservation(sellers, judge(listing('二手 RTX3060 12G', 6000, { seller: 'b' }), 'RTX 3060'), t(2));
  assert.equal(groupEntities(sellers).entities.length, 2);
});

test('re-reading a listing refreshes it; changes are events; history is replayed per day; review retires a price', () => {
  const records = new Map();
  const t = day => `2026-12-${String(day).padStart(2, '0')}T00:00:00.000Z`;
  const item = listing('I5 13600K 拆機', 5600);
  const seen = (price, extra = {}) => judge({ ...item, price, ...extra }, 'i5-13600K');
  assert.equal(recordObservation(records, seen(5600), t(1)), 'inserted');
  assert.equal(recordObservation(records, seen(5600), t(1)), 'touched'); // same search twice, or a concurrent retry
  assert.equal(recordObservation(records, judgeListing({ ...item, price: 5600 }, '13600K', { references }), t(2)), 'touched'); // another keyword
  assert.equal(recordObservation(records, seen(5300), t(3)), 'changed');
  assert.equal(recordObservation(records, seen(9999), t(2)), 'stale');
  const record = [...records.values()][0];
  assert.deepEqual(record.keywords, ['i5-13600K', '13600K']);
  assert.deepEqual(record.events.map(event => event.listedPrice), [5600, 5300]);
  // A later change never rewrites an earlier day.
  assert.equal(periodSummary(records, { asOf: t(2) }).median, 5600);
  assert.equal(periodSummary(records, {}).median, 5300);

  // Same price, another listing ID: a different listing.
  const other = listing('i5-13600K 拆機 自用', 5300);
  recordObservation(records, judge(other, 'i5-13600K'), t(3));
  assert.deepEqual(periodSummary(records, { modelKey: 'i513600k' }), { count: 2, min: 5300, median: 5300, max: 5300, unjudged: 0 });
  // Once sold, it leaves the listed statistics and enters the sold ones, from that day on.
  assert.equal(recordObservation(records, judge({ ...other, name: 'i5-13600K 拆機 自用 已售出', isSold: true }, 'i5-13600K'), t(5)), 'changed');
  assert.equal(periodSummary(records, { modelKey: 'i513600k' }).count, 1);
  assert.equal(periodSummary(records, { modelKey: 'i513600k', saleState: 'sold' }).count, 1);
  assert.equal(periodSummary(records, { modelKey: 'i513600k', asOf: t(4) }).count, 2);
  // A later observation that goes to review retires the current price, but not the days it was valid.
  assert.equal(recordObservation(records, seen(20000), t(6)), 'changed');
  assert.equal(periodSummary(records, { modelKey: 'i513600k' }).count, 0);
  assert.equal(periodSummary(records, { modelKey: 'i513600k', asOf: t(4) }).count, 2);

  // A price no reference could judge is counted apart and only enters the figures on request.
  recordObservation(records, judge(listing('RTX 4070 二手', 36500), 'RTX 4070'), t(5));
  assert.deepEqual(periodSummary(records, { modelKey: 'rtx4070' }), { count: 0, unjudged: 1 });
  assert.equal(periodSummary(records, { modelKey: 'rtx4070', includeUnjudged: true }).median, 36500);
  // Nothing is created from an observation that never qualified.
  assert.equal(recordObservation(new Map(), judge(listing('RTX 4060 電競顯卡 現貨', 7000), 'RTX 4060'), t(1)), 'skipped');
});
