const test = require('node:test');
const assert = require('node:assert/strict');
const { isComputerProduct, rutenCondition } = require('../src/services/computer-product');
const { filterSearchResults, searchProductsWithMeta, marketChartFlags } = require('./helpers/market-search');
const { rankRecommendations } = require('../src/services/recommendation');
const { searchUsedProducts } = require('../src/services/used-search');

function product(name, price = 500) {
  return { name, price, platform: '測試平台', url: `https://example.com/item/${encodeURIComponent(name)}` };
}

test('laptop recommendations and market searches reject books even when titles mention computer models', () => {
  const ebook = product('行動運算新體驗:筆記型電腦市場與產品發展趨勢分析(電子書)', 7200);
  const books = [ebook,
    product('RTX4060 顯示卡與 i5-14400 電腦選購指南 電子書', 6000),
    product('筆電維修手冊 紙本書', 6000),
    product('Kindle 電子書閱讀器 laptop notebook', 6000),
    product('Laptop buying guide e-book', 6000)];
  const laptop = product('【筆記型電腦 手提電腦】14吋高刷款 全新固態盤 WIN10系統 辦公娛樂本 超長續航本', 7000);
  const knownLaptop = product('ASUS Vivobook 筆記型電腦 i5-12400 16GB SSD 附贈電子書', 15000);
  const bag = product('BORDER CARRY-ON 40 多功能旅行背包40L(可調節肩帶).雙肩後背包.行李箱.旅行袋/可容筆記型電腦/ 154920', 7500);
  const result = rankRecommendations({ budget: 20000, usage: 'office', productType: 'laptop', condition: 'new' }, [...books, bag, laptop, knownLaptop]);
  assert.deepEqual(new Set(result.recommendations.map(item => item.title)), new Set([laptop.name, knownLaptop.name]));
  for (const book of books) assert.equal(isComputerProduct(book), false, book.name);
  for (const precise of [false, true]) {
    assert.deepEqual(filterSearchResults([ebook, bag, laptop], { keyword: '筆記型電腦', precise }).map(item => item.name), [laptop.name]);
  }
});

test('computer filter preserves whole computers, components and peripherals without a recommendation price floor', () => {
  const names = ['Acer RB102 迷你桌機', 'MacBook Air M4', 'Intel Core i5-12400F',
    'ASUS RTX5060-O8G', '二手 GTX 970', 'DDR5 32GB', 'Samsung NVMe SSD 1TB',
    'B650 主機板', '650W 電源供應器', 'CPU 散熱風扇', '電腦機殼', 'USB 鍵盤', '無線滑鼠', '27 吋螢幕'];
  assert.deepEqual(filterSearchResults(names.map(name => product(name)), { keyword: '電腦' }).map(item => item.name), names);
});

test('unrelated titles are rejected despite computer words, model numbers or descriptions', () => {
  const names = ['無線電鑽主機', '食物處理器', '電腦桌 RTX 4060', '電競椅 i5-12400F',
    '空氣清淨機', 'Nintendo Switch 遊戲主機', '便椅 HT4060-BL', '品牌運動鞋', 'ASUS 品牌商品'];
  for (const name of names) {
    assert.equal(isComputerProduct({ name, specificationText: 'CPU RTX 4060 電腦' }), false, name);
  }
  assert.equal(isComputerProduct(null), false);
  assert.equal(isComputerProduct({ name: 'ＲＴＸ　５０６０ 顯示卡' }), true);
});

test('cached retail and used market results both pass through the common computer filter', async () => {
  const desktop = product('文書主機 i5-12400F', 10000);
  const used = { ...product('二手 650W 電源供應器'), source: 'carousell', condition: 'used' };
  const result = await searchProductsWithMeta({ keyword: '電腦', platforms: 'sinya,carousell' }, {
    getMarketData: async () => ({ products: [desktop, product('電鑽主機', 2000)], meta: { cached: true, updatedAt: 123 } }),
    searchUsedProducts: async () => ({ data: [used, { ...product('二手遊戲主機'), source: 'carousell' }],
      meta: { sourceStatus: { carousell: { status: 'ok', count: 2, filtered: 0 } } } })
  });
  assert.deepEqual(result.data.map(item => item.name), [used.name, desktop.name]);
  assert.equal(result.meta.cached, true);
  assert.equal(result.meta.sourceStatus.carousell.count, 1);
  assert.equal(result.meta.sourceStatus.carousell.filtered, 1);
});

test('screenshot listings are excluded from desktop searches while PC controllers remain searchable as peripherals', () => {
  const names = ['Dyson V6無線吸塵器主機無電池 (兩台合售)',
    '【雷達】momo獨規品 超智慧薄型液體電蚊香-無臭無味/無香精(10補充贈1主機)',
    '【主機筆電加購價】【PowerA】PC專用無線遊戲手把- 戰龍',
    '【finamill】電動香料研磨器(一主機可換多個調味料罐 節省收納空間)'];
  const desktop = product('文書主機 i5-12400F', 10000);
  assert.deepEqual(filterSearchResults([...names.map(name => product(name)), desktop], { keyword: '主機' }), [desktop]);
  assert.deepEqual(filterSearchResults(names.map(name => product(name)), { keyword: '筆電' }), []);
  assert.equal(isComputerProduct(product(names[2])), true);
  assert.deepEqual(filterSearchResults(names.map(name => product(name)), { keyword: '手把' }).map(item => item.name), [names[2]]);
  const office = { budget: 30000, usage: 'office' };
  for (const productType of ['desktop', 'laptop']) {
    assert.deepEqual(rankRecommendations({ ...office, productType }, [product(names[2], 6000)]).recommendations, []);
  }
});

test('used source eligibility rejects unrelated products before counting its results', async () => {
  const candidates = ['二手電腦桌', '二手電腦機殼'].map((name, index) => ({
    ...product(name), source: 'carousell', verified: true, evidence: '二手正常使用',
    url: `https://tw.carousell.com/p/${index}`
  }));
  const result = await searchUsedProducts({ keyword: '電腦', platforms: 'carousell' }, {
    searchers: { carousell: async () => candidates }
  });
  assert.deepEqual(result.data.map(item => item.name), ['二手電腦機殼']);
  assert.equal(result.meta.sourceStatus.carousell.filtered, 1);
});

test('recommendations share the same unrelated-product exclusion, including component requests', () => {
  const options = { budget: 30000, usage: 'office', productType: 'desktop' };
  assert.deepEqual(rankRecommendations(options, [product('電腦桌 i5-12400F RTX4060', 6000)]).recommendations, []);
  assert.deepEqual(rankRecommendations({ ...options, productType: 'component', componentType: 'cpu' },
    [product('食物處理器 i5-12400F', 6000)]).recommendations, []);
});

test('precise part searches drop whole PCs, part bundles, multi-model listings and card hardware', () => {
  const titles = list => list.map(name => product(name, 9000));
  const precise = (keyword, items) => filterSearchResults(items, { keyword, precise: true }).map(item => item.name);
  const cpu = titles([
    'intel i5-12400 台灣公司貨 賣CPU 1顆',
    'Intel Core i5-12400 6核12緒 LGA1700 二手 無盒裝 CPU 處理器',
    'Inteli5 12400F 13400F 14490F搭微星華碩B760m H610主板CPU套裝',
    'Intel I5-12400/32GB/240水冷 玻璃透側主機',
    'PRO H610M-E DDR5 主機板+Intel i5-12400【6核/12緒】',
    'PRIME-H610M-K-CSM 主機板 + Intel Core i5-12400 盒裝處理器',
    '【量大可優惠】i5-12400 12500 正式版 不能睿頻 處理器 CPU',
    '<可開票>i5-12400 12500 12600 12400F 1'
  ]);
  const expected = ['intel i5-12400 台灣公司貨 賣CPU 1顆', 'Intel Core i5-12400 6核12緒 LGA1700 二手 無盒裝 CPU 處理器'];
  for (const keyword of ['i5 12400', 'i5-12400', 'intel i5-12400', 'inteli5-12400']) {
    assert.deepEqual(precise(keyword, cpu), expected, keyword);
  }
  const gpu = titles([
    '華碩 DUAL RTX 4060 O8G 顯示卡',
    'Infinite S3系列 - i5處理器 - 16G記憶體 / 1TB+512G SSD / RTX4060電競顯卡 / Win11 專業版電腦',
    '〈限時〉DUAL-RTX4060-O8G 顯示卡+美光 2TB M.2 SSD(含散熱片)',
    '〈鈔省價〉DUAL-RTX4060-O8G 顯卡+美光 D5-6000 16G 記憶體《白》',
    '華碩 猛禽TUF STRIX-RTX4060 4070 顯卡擋板擋片',
    '超低價ZOTAC/索泰RTX4060 4060Ti AMP 顯卡靣板帶風扇'
  ]);
  assert.deepEqual(precise('RTX 4060', gpu), ['華碩 DUAL RTX 4060 O8G 顯示卡']);
  // Suffixes written with a space and unit numbers are not mistaken for a second model.
  assert.deepEqual(precise('RTX 4080 SUPER', titles(['華碩 TUF RTX 4080 SUPER 16G 2610MHz 2024年款'])).length, 1);
  assert.deepEqual(precise('R5-3600', titles(['AMD R5 3600 二手 DDR4 3600 適用'])).length, 1);
});

test('spec lists are whole computers while parts that only mention a computer stay parts', () => {
  const { classifyComputerProduct } = require('../src/services/computer-product');
  assert.equal(classifyComputerProduct('Infinite S3系列 - i5處理器 - 16G記憶體 / 1TB SSD / RTX4060 / Win11 專業版電腦').label, 'whole_desktop');
  assert.equal(classifyComputerProduct('ASUS TUF A15 R7 16G記憶體 512G SSD RTX4060 筆電').label, 'whole_laptop');
  assert.equal(classifyComputerProduct('RTX 4060 8G 顯示卡 適用電競電腦').label, 'part_gpu');
  assert.equal(classifyComputerProduct('艾爾莎 RTX3050 顯示卡 遊戲獨顯 8G顯存 電競電腦顯卡').label, 'part_gpu');
  assert.equal(classifyComputerProduct('Intel Arc B580 12G 顯示卡').label !== 'bundle', true, 'Arc B580 is a card, not a B-series chipset');
  assert.equal(classifyComputerProduct('華碩 TUF B760M-PLUS WIFI D4 主機板').label, 'part_motherboard');
});

test('precise search keeps single parts the trained model mislabels and rejects the listing types found in market testing', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 9000)], { keyword, precise: true }).length === 1;
  // Kept: plain cards and CPUs, glued VRAM, hyphenated suffixes, platform words, flawed but working CPUs.
  for (const [keyword, name] of [
    ['RX6600', 'Asus RX6600 顯卡'],
    ['RTX4070SUPER', '【電競遊戲】RTX 4070 SUPER 顯示卡 顯卡 電腦顯卡 電競顯卡 遊戲顯卡 O12G GAMING'],
    ['RX7800XT', '【量大渴優會】瀚凱RX7800XT16G顯卡壹張'],
    ['RTX-5070-Ti', '【GIGABYTE 技嘉】GeForce RTX 5070 Ti GAMING OC 16G 顯示卡'],
    ['R5-7600X', '【五星好評】AMD銳龍七代 7000系列處理器 6核12線程AM5接口R5 7600X 盒裝CPU'],
    ['R7-7800X3D', '【可開統編2】R7 7800X3D 全新散片 CPU處理器桌上型電腦電腦電競3D遊戲'],
    ['i7-13700K', '【可開票】i7-13700K 正式版 1700針 記憶體單通道 特價處理'],
    ['RX9070XT', '宏碁 Nitro Radeon RX9070XT 16GB OC (std:3100MHz/三風扇/三年保/長29.7cm)'],
    ['RX9070XT', '藍寶石 NITRO+氮動 RX 9070 XT 16GB D6 OC (std:3060MHz/三風扇/註冊五年保/長33cm)']
  ]) assert.equal(precise(keyword, name), true, name);
  // Rejected: computers, bundles, board listings, multi-model lists, server parts, dead parts.
  for (const [keyword, name] of [
    ['i7-14700', 'Intel 14代I7二十核心{夢醒}影音文書機(I7-14700/H610/8G/512G M.2)'],
    ['R7-7800X3D', '【微星平台】R7八核心 X3D處理器{淡泊}電競電腦(R7-7800X3D/B650/16G D5/1TB)'],
    ['i5-13400F', 'Nitro N50-650 (i5-13400F/32G/1TBX2+1TSSD/P1000_4G/W11P)特仕版'],
    ['i5-12400', 'i5-12400 32G RAM 整套'],
    ['RTX5070Ti', '【MSI 微星】RTX 5070 Ti 16G SHADOW 3X OC 顯示卡(組合包A)'],
    ['RTX5070Ti', '【ASUS 華碩】PRIME-RTX5070TI-16G 顯示卡+ROG GS-BE18000 WiFi 7 AiMesh 路由器'],
    ['RX7800XT', '【量大價優】藍寶石RX7800XT 16G白金版配金河田白金電源'],
    ['i5-14400F', '〈鈔省價〉i5-14400F+希捷 新梭魚 4TB 硬碟'],
    ['i5-13400F', '13代Intel CPU 全新B760M GAMING X 電腦主板 i5 13400F 13600K 支援PCI-E'],
    ['R5-5600', '<可開票>技嘉B550MDS3HAC帶WiFi煮版之池AMD銳龍r55600/57'],
    ['RTX5060', '【可開發票】華碩ROG RTX5060 5060Ti4060 4060Ti天選雪豹巨齒鯊猛禽遊戲顯卡'],
    ['RX6600', '【量大可優惠】原裝拆機HP rx6600電源 型號：0957-2198 0957-2320'],
    ['i9-14900K', '【量大價優】Intel i9-14900K壞件CPU，成色幾乎全新，可通電風扇轉，嚸不亮']
  ]) assert.equal(precise(keyword, name), false, name);
});

test('shorthand keywords name the exact model, so precise search still drops computers and bundles', () => {
  const policy = require('../public/market-search-policy');
  const { normalizeSearchKeyword } = require('../src/utils/search-keyword');
  const parse = keyword => {
    const target = policy.intent(normalizeSearchKeyword(keyword));
    return target.kind === 'model' ? `${target.category}:${target.family}${target.suffix || ''}` : null;
  };
  assert.equal(parse('7800x3d'), 'part_cpu:7800x3d');
  assert.equal(parse('AMD 5600X'), 'part_cpu:5600x');
  assert.equal(parse('intel 12400'), 'part_cpu:12400');
  assert.equal(parse('14700k'), 'part_cpu:14700k');
  assert.equal(parse('4070s'), 'part_gpu:4070super');
  assert.equal(parse('5070 Ti 16G'), 'part_gpu:5070ti');
  assert.equal(parse('9070 xt'), 'part_gpu:9070xt');
  assert.equal(parse('3600xt'), 'part_cpu:3600xt');
  assert.equal(parse('13代 i5'), null);
  assert.deepEqual(policy.storeQueries(normalizeSearchKeyword('7800x3d')), ['7800x3d', 'R7-7800X3D']);
  assert.deepEqual(policy.storeQueries(normalizeSearchKeyword('RTX 4070 SUPER')), ['RTX4070SUPER', 'RTX-4070-SUPER']);

  const precise = (keyword, name) => filterSearchResults([product(name, 9000)], { keyword: normalizeSearchKeyword(keyword), precise: true }).length === 1;
  assert.equal(precise('7800x3d', '【海外之家】銳龍R7 7800X3D散片CPU全新 8核心16執行緒'), true);
  assert.equal(precise('7800x3d', 'R7-7800X3D 八核/B650/16G/1T/龍蝦機/微星平台【天使之境】AI 文書 商務 電腦'), false);
  assert.equal(precise('14700', 'Core i7-14700 中央處理器 盒裝'), true);
  assert.equal(precise('14700', 'Core i7-14700F 中央處理器 盒裝'), false);
  assert.equal(precise('4070s', '微星RTX4070 SUPER 12G GAMING X SLIM游戲顯卡'), true);
  assert.equal(precise('4070s', '微星RTX4070TI SUPER 16G VENTUS OC 游戲顯卡'), false);
  // A brand in the shorthand still filters by brand.
  assert.equal(precise('微星 4060 顯示卡', 'MSI RTX 4060 VENTUS 2X 8G 顯示卡'), true);
  assert.equal(precise('微星 4060 顯示卡', '華碩 DUAL RTX 4060 O8G 顯示卡'), false);
});

test('precise search drops card accessories, books, D variants, laptops and paid bundles, but keeps free gifts', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 9000)], { keyword, precise: true }).length === 1;
  for (const [keyword, name] of [
    ['RTX4090', '【可開發票】華顧顯示卡支架RTX4090顯示卡千斤頂合金3070防壓彎托架磁吸顯示卡伴侶'],
    ['RTX4090', '【可開統編1】寒徹鋁合金顯示卡支架電腦機箱通用RTX4090遊戲顯示卡防變形支撐托架'],
    ['RTX4090', '黑色rtx4090系列90度顯卡12vwr直角轉接頭轉換器過負載600w'],
    ['RTX4090', '【可開票】原裝微星 索泰 銘瑄 映眾影馳RTX4090橵惹器 原裝橵惹器 成色如圖很新'],
    ['RTX4090', 'ROG-STRIX-RTX4090 D-24G-GAMING 40系顯咯 遊戲辦公渲染華碩'],
    ['RTX5090', '25年33周出廠技嘉 RTX 5090 D V2 24G'],
    ['RTX5090', 'The RTX 5090 Blueprint: A Guide for Power Users'],
    ['RTX5090', 'MSI Titan 18 HX 96G 6TB RTX 5090 電競筆電 Ultra-9 285HX AI 微星 18吋'],
    ['RX7900XTX', '藍寶石RX 7900xtx超白金 顯卡改色 個性定制;主題MOD噴塗'],
    ['RX7900XTX', '藍寶石 radeon rx 7900 xtx/xt 系列黑神話悟空臺式機遊戲顯示卡'],
    ['RTX3060', '【ASUS 華碩】(2入)Dual GeForce RTX3060 V2-OC-12GB 顯示卡'],
    ['RTX3060', 'RTX3060 12G/600W PSU/FAN(售)'],
    ['i512600K', '【可開統編】華碩ROGB660煮機版搭英特爾12代i512600K/F12400F盒裝CPU討裝']
  ]) assert.equal(precise(keyword, name), false, name);
  for (const [keyword, name] of [
    ['RTX4090', '【強盛嚴選】七彩虹iGame RTX4090火神顯卡,24G顯存'],
    ['RTX4060', '華碩 RTX4060 Dual O8G 顯示卡 GDDR6 D6'],
    ['RTX3060', '索泰 RTX3060 Twin Edge 顯示卡 *送 全漢 650W(金牌)'],
    ['i5-12400', 'i5-12400 盒裝 加贈 8G 記憶體'],
    ['R9-7950X3D', '【永盛】R9-7950X3D 正式版無暗病 通道全  郵送矽脂 質保'],
    ['RX7900XTX', '{滿額免運}·撼訊RX7900XTX24G紅魔顯示卡']
  ]) assert.equal(precise(keyword, name), true, name);
});

test('precise search leaves out listings whose price is only a starting point for haggling or inquiry', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 9000)], { keyword, precise: true }).length === 1;
  for (const [keyword, name] of [
    ['i7-14700', '【可急件】全新拆機 I7-14700正式版CPU 感興趣的話點“我想要”和我私聊吧~'],
    ['R7-7800X3D', '需要的詢價 AMD銳龍R7 7800X3D盒裝CPU處理器'],
    ['RTX5070Ti', '議價260425 TUF RTX5070TI-O16G-GAMING 臺是機顯卡可議價可開票'],
    ['RTX5090', '【全新現貨 】英偉達 RTX5090 32G FE 公版咨詢有優惠'],
    ['RTX3060', 'RTX3060 12G 顯示卡 有意者請留言']
  ]) assert.equal(precise(keyword, name), false, name);
  assert.equal(precise('i7-13700K', '【量大可優惠】i7 13700k 13代正式版CPU 實物如圖片 標價不議價'), true, 'a fixed price stays');
  assert.equal(filterSearchResults([product('需要的詢價 AMD銳龍R7 7800X3D盒裝CPU處理器', 9000)], { keyword: 'R7-7800X3D' }).length, 1,
    'ordinary search is unchanged');
});

test('part searches by spec keep the single part and drop other sizes, bundles, computers, external drives and server parts', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 3000)], { keyword, precise: true }).length === 1;
  // Keywords arrive without spaces, as the site sends them.
  for (const [keyword, name] of [
    ['750W電源供應器', '【金牌全模組】長城 750W電源供應器 電腦電源 全模組電源 80Plus金牌'],
    ['海韻FOCUSGX-750', '免運海韻新品FOCUSGX-750金牌ATX3.0版本'],
    ['DDR532G', '金士頓 FURY Beast DDR5 6000 32GB(16GBx2) 桌上型超頻記憶體'],
    ['DDR532G', '限時下殺三星DDR532G5600MHz筆記本內存條'],
    ['DDR432G', '<可開票>玖合DDR432G16Gx23600MHz桌面電腦嘰內存條拆嘰件'],
    ['DDR5600032G記憶體', '限時夏殺金百達黑刃DDR5600032G(16g*2)C28海力士阿顆利臺是機電腦煮機內存條'],
    ['B760M', 'MSI PRO B760M-P DDR4 LGA 1700 Intel B760 Micro ATX Motherboard'],
    ['B760M', '技嘉 B760M H DDR4 (M-ATX/1H1A/Realtek Gb/註冊四年保) 6+1+1相供電'],
    ['TUFB760M-PLUS', '<可開票>華碩TUFB760M-PLUS重咆手D5支持14代CPU'],
    ['990PRO2TB', '【Samsung 三星】990 PRO 2TB Gen4 PCIe SSD固態硬碟 含散熱(MZ-V9P2T0CW/PS5'],
    ['NV31TB', '{滿額免運}·金士頓NV31TB固態映迭,型號SNV3S/1000G'],
    ['IronWolf4TB', '【SEAGATE 希捷】IronWolf 4TB 3.5吋 5400轉 256MB NAS 內接硬碟(ST4000VN006)'],
    ['4TB傳統硬碟', '【TOSHIBA 東芝】企業級硬碟 4TB 3.5吋 SATAIII 7200轉硬碟 五年保固 (MG10ADA400E)'],
    ['BarraCuda2TB', '【量大可優惠】希捷+BarraCuda+2TB+3.5寸+SATA+ST2000DM008']
  ]) assert.equal(precise(keyword, name), true, name);
  for (const [keyword, name] of [
    ['RM850e', '海盜船 RM750e 750W 金牌 全模組 電源供應器'],
    ['海韻FOCUSGX-750', '{75折下殺}海韻FOCUSGX750W金牌COREGX650W全模組850W電腦1000W電源'],
    ['750W電源供應器', '【高效穩定】HP伺服器電源 750W電源供應器 DPS-750AB-8 DL380P G8 Gen8'],
    ['850W電源供應器', '松下原裝850W電源供應器 mSmF092L1U2m 實物圖 高效能穩定輸出 拆松下伺850W'],
    ['DDR432G', '鎂光DDR432G2RX42933ECCREGDELL記憶體MTA36ASF4G72PZ-2G9'],
    ['DDR516G', 'RAM+MB組合【金士頓】★DDR5 5600 16G記憶體(KVR56U46BS8-16)+技嘉 B850M主機板'],
    ['B760M', 'MSI B760 GAMING PLUS WIFI DDR4 ATX 主機板'],
    ['B760M', '【MSI 微星】PRO B760M-A WIFI 主機板+Intel i5-14400 10核/16緒(M+C 組合包)'],
    ['B650M主機板', '【可急件】AMD技嘉AORUS B650M/B850M/X870E腦主板'],
    ['IronWolf4TB', '【SEAGATE 希捷】IronWolf Pro 4TB 3.5吋 7200轉 256MB NAS內接硬碟(ST4000NT001)'],
    ['SN850X1TB', 'WDBLACK西部數據SN770/SN850X 1TB固態硬盤M2筆記本桌面電腦機'],
    ['NV31TB', '【BIWIN】BIWIN 佰維 NV3500 1TB M.2 2280 PCIe Gen3x4 SSD固態硬碟'],
    ['1TBSSD', 'MSI微星 Modern 15 F1MXG-1023TW 15.6吋輕薄商用筆電(Core 7 150U/16G/1TB SSD/W11)'],
    ['4TB傳統硬碟', 'WD My Passport 4TB 2.5吋行動硬碟'],
    ['8TB硬碟', 'SAMSUNG 三星 移動固態硬碟 T5 EVO 8TB USB 3.2 Gen 1'],
    ['BarraCuda2TB', '【量大可優惠】出售西數和希捷2TB硬盤,有WD Blue、WD Purple、Seagate Barracuda'],
    ['WD藍標2TB', '〈鈔省價〉NV3 1TB M.2 PCIe SSD+WD 藍標 2T 硬碟']
  ]) assert.equal(precise(keyword, name), false, name);
});

test('a model followed by 電腦 finds desktops and laptops, 主機 or 桌上型電腦 desktops only, 筆電 laptops only', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 40000)], { keyword, precise: true }).length === 1;
  const desktop = '【Acer 宏碁】i7 RTX4060 十六核心電腦(N50-650/i7-13700F/32G/2TB HDD+2TB SSD/RTX4060-8G/W11P)';
  const laptop = '【MSI 微星】特仕版 16吋RTX4060電競筆電(VenturePro AI 16/U7-155H/32G/1TB SSD/A1VFG-039TWNN)';
  assert.equal(precise('RTX4060電腦', desktop), true);
  assert.equal(precise('RTX4060電腦', laptop), true);
  assert.equal(precise('RTX4060桌上型電腦', desktop), true);
  assert.equal(precise('RTX4060桌上型電腦', laptop), false);
  assert.equal(precise('RTX4060筆電', laptop), true);
  assert.equal(precise('RTX4060筆電', desktop), false);
  for (const [keyword, name] of [
    ['RTX4060電腦', '技嘉 RTX 4060 WINDFORCE OC 8G 顯示卡'],
    ['RTX4060電腦', 'Nitro N50-650系列 -i7處理器 /16G記憶體 / 1TB+512G SSD / RTX4060Ti電競顯卡 / Win11專業版電腦'],
    ['i5-12400電腦', '(DIY)B760平台【深淵回聲1】GeForce RTX5060 8G 電競電腦(i5-12400F/B760/16G D5/512G)'],
    ['i7-14700主機', '【C+M超值組】 華碩 TUF GAMING B760M-PLUS WIFI D4 主機板 + Intel Core i7-14700 盒裝處理器'],
    ['RTX5070桌上型電腦', '【MSI 微星】+27型2K 180Hz曲面電競螢幕★i5 RTX5070電競電腦(Infinite S3/i5-14400F/16G/1TB SSD/W11)'],
    ['RTX5070桌上型電腦', '七彩虹iGame電腦煮機13400f12400f14600kfrtx5060tiRTX5070顯示卡桌上型電腦'],
    ['RTX5070桌上型電腦', '【巨齒鯊散熱】RTX 5070 電競顯卡 ATS Ge O12G 顯示卡 遊戲顯卡 電腦顯卡 獨立顯卡 桌上型電腦'],
    ['RTX5060筆電', '遊戲手把組★【GIGABYTE 技嘉】16吋Ryzen AI 7 350 RTX5060電競筆電(1VH93TWC93AH/16G/512G/W11)']
  ]) assert.equal(precise(keyword, name), false, name);
  for (const [keyword, name] of [
    ['i5-12400電腦', '【技嘉平台】i5六核{阿特拉10630}文書電腦(i5-12400/B760/32G/500G/WIFI)'],
    ['RTX5070桌上型電腦', 'Acer 宏碁 Predator PO3-665 10核心電競桌上型電腦(CU5-225F/32GB/1TB/RTX5070/Win11)'],
    ['i5-14400F主機', '【微星】14代i5 14400F/RTX5060Ti直播遊戲電腦主機DIY組裝臺式整機']
  ]) assert.equal(precise(keyword, name), true, name);
});

test('listings marked 停賣 are hidden like sold ones', () => {
  assert.equal(filterSearchResults([product('B850MPOWER(停賣)', 6500)], { keyword: 'B850M' }).length, 0);
});

test('precise mode writes part and computer exclusions into the exclude box, and toggling off removes only those', () => {
  const policy = require('../public/market-search-policy');
  assert.deepEqual(policy.suggestedExcludes('IronWolf4TB'), ['外接', '行動硬碟', '固態', '組合']);
  assert.deepEqual(policy.suggestedExcludes('RTX4060筆電'), ['主機板', '組合包', '超值組', '電競主機']);
  const on = policy.updateExcludes('福利品', [], 'DDR532G', true);
  assert.equal(on.value, '福利品 伺服器 ECC 組合');
  assert.equal(policy.updateExcludes(on.value, on.autoWords, 'DDR532G', false).value, '福利品');
});

test('Core Ultra models are read in every spelling, and Plus chips match with or without the word', () => {
  const policy = require('../public/market-search-policy');
  const model = title => policy.models(title).map(m => m.model);
  for (const title of ['Core Ultra 7 265K', 'Ultra7 265K 盒裝', 'U7-265K', 'CU7-265K', '酷睿ULTRA 7 U7 265K', 'Ultra7265K']) {
    assert.ok(model(title).includes('ultra7265k'), title);
  }
  assert.deepEqual(model('Ultra 7 270K Plus'), model('Ultra 7-270KP'));
  assert.deepEqual(model('(Ultra 7-155H/16G/512G)'), ['ultra7155h']);
  assert.equal(policy.intent('Ultra7265K').kind, 'model');
  assert.deepEqual(policy.storeQueries('Ultra7265K'), ['Ultra7265K', 'U7-265K']);
  assert.ok(policy.suggestedExcludes('Ultra 7 265K').length > 0, 'precise search opens for Core Ultra');
  assert.ok(policy.suggestedExcludes('Ultra 7 155H 筆電').length > 0, 'and for Core Ultra computers');
});

test('Core Ultra precise search keeps the single chip and drops boards sold with it, other chips and computers', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 9000)], { keyword, precise: true }).length === 1;
  for (const [keyword, name] of [
    ['Ultra7265K', '免運Ultra7265K盒裝CPU'],
    ['Ultra7265K', '【可開發票】【公司現貨】【自營】INTEL英特爾 酷睿ULTRA 7 U7 265K 盒裝CPU臺式機處理器'],
    ['Ultra5250KPlus', '限時夏殺權心ULTRA5250KPLUS盒裝質保三年'],
    ['Ultra5225F', '【Intel 英特爾】Ultra5-225F/10核10緒/3.3G/1851有風扇-AI']
  ]) assert.equal(precise(keyword, name), true, name);
  for (const [keyword, name] of [
    ['Ultra7265K', '【可開發票】intel英特爾Ultra 7 265K華碩z890主板吹雪u7265K主板cpu'],
    ['Ultra7265K', '【量大價優】【intel旗艦】IPO超頻14600KF電腦Ultra7265K彈藥庫'],
    ['Ultra7265K', 'Ultra 7 265KF 散片'],
    ['Ultra7265K', '(DIY)微星Z890平台【御召茶2】AI效能電腦-黑(U7-265K/Z890/32G D5/500G_M.2/WIFI)'],
    ['Ultra9285K', '華碩ROG MAXIMUS Z890 HERO主板英特爾Ultra U9 285K盒裝']
  ]) assert.equal(precise(keyword, name), false, name);
});

test('Core Ultra computer searches find desktops or laptops with that exact chip and leave out bundles', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 40000)], { keyword, precise: true }).length === 1;
  for (const [keyword, name] of [
    ['Ultra7265K桌機', '【華碩平台】Intel二十核Quadro A400{聯邦達文西}繪圖機(U7-265K/B860/32G/1TB)'],
    ['Ultra5225電腦', '【DELL 戴爾】S+級福利品★Ultra 5十核心小型電腦(ECS1250/U5-225/16G/512G SSD/W11P)'],
    ['Ultra7155H筆電', 'Aspire Lite AL15-74P-712A 15.6吋 輕薄筆電 銀(U7-155H/16G/512G SSD/W11)']
  ]) assert.equal(precise(keyword, name), true, name);
  for (const [keyword, name] of [
    ['Ultra5225電腦', '【Lenovo】+1TB SSD★U5 十核商用電腦(Neo 50t G6/Ultra 5-225/16G/512G SSD/W11P)'],
    ['Ultra5225電腦', '【ASUS 華碩】Ultra 5 十四核迷你電腦(NUC/U5-225H/8G/256G SSD/W11P)'],
    ['Ultra7155H筆電', '【Acer】Office2024★16吋Ultra 7輕薄AI效能筆電(Aspire Lite/AL16-74P-70L5/Ultra 7-155H/16G/512G/W11)'],
    ['Ultra7155H筆電', '【Acer】65W快充組★16吋Ultra 7輕薄AI效能筆電(Aspire Lite/AL16-74P-70L5/Ultra 7-155H/16G/512G/W11)'],
    ['Ultra7265K桌機', 'NUC 15 Pro系列-U7處理器-32G記憶體/1TB SSD+1TB SSD/Win11 專業版電腦(U7-255H)']
  ]) assert.equal(precise(keyword, name), false, name);
});

test('CPU and card computer searches drop sleeves, boxes and multi-card listings, and read laptop chip suffixes', () => {
  const precise = (keyword, name) => filterSearchResults([product(name, 40000)], { keyword, precise: true }).length === 1;
  for (const [keyword, name] of [
    ['R77840HS筆電', '【ASUS 華碩】15.6吋Ryzen 7輕薄筆電(VivoBook M1502XA/Ryzen7-7840HS/8G/512G SSD/W11)'],
    ['RTX5050筆電', 'GAMING A16 3THK3TW893SH 黑(R7 260/16G/512G SSD/RTX5050 8G/W11/16)筆電'],
    ['i7-1360P筆電', 'ASUS Vivobook S14 14吋輕薄筆電(i7-1360P/16G/512G SSD/W11)']
  ]) assert.equal(precise(keyword, name), true, name);
  for (const [keyword, name] of [
    ['RTX5050筆電', '【 ANCASE 】 MSI Cyborg 15 Core7 RTX5050 15.6 吋 輕薄雙層皮套電腦筆電保護包'],
    ['i7-13620H筆電', '【德勝百貨】雷神筆電箱子911X i7-13620H 16G 5資訊客服報價'],
    ['R57500F電腦', '【原廠品質驗證】CZZAMD銳龍R57500F/RTX4060TI/RTX/RTX3060顯卡遊戲主機微電腦'],
    ['R57500F電腦', '【原廠驗證】R5 7500F RTX 4060 Ti RTX 3060 顯卡 遊戲顯卡 電腦顯卡 桌上型顯卡']
  ]) assert.equal(precise(keyword, name), false, name);
});

test('a CPU series before a computer word finds every computer of that series; Core i takes Core Ultra, not the reverse', () => {
  const policy = require('../public/market-search-policy');
  const shown = (keyword, name, precise = true) => filterSearchResults([product(name, 40000)], { keyword, precise }).length === 1;
  const i7Desktop = '【Acer 宏碁】i7 二十核心 家用電腦 (XC-1785/i7-14700/32G/1TB+1TB SSD/W11)';
  const u7Desktop = 'ASUS 華碩 H-S700MF-007265009W 桌上型電腦(Intel Core Ultra 7 265/16GB/1TB SSD/500W/Win11 Home)';
  const i5Laptop = '【Lenovo】特仕版 15.6吋電競筆電(LOQ 15IRX9 83DV01J3TW/i5-13450HX/16G+16G/512G/RTX4050/W11)';
  const u5Laptop = 'Lenovo Yoga Slim 7 Ultra 83QK0038TW 奶霜白(Ultra 5 325/32G/1TB SSD/14吋2.8K/Win11)輕薄AI筆電';
  assert.equal(shown('i7桌電', i7Desktop), true);
  assert.equal(shown('i7桌電', u7Desktop), true, 'i7 takes Core Ultra 7');
  assert.equal(shown('u7桌機', u7Desktop), true);
  assert.equal(shown('u7桌機', i7Desktop), false, 'u7 does not take Core i7');
  assert.equal(shown('i5電腦', i5Laptop), true, '電腦 takes laptops');
  assert.equal(shown('i5電腦', u5Laptop), true);
  assert.equal(shown('i5桌機', i5Laptop), false, '桌機 takes desktops only');
  assert.equal(shown('i7筆電', i5Laptop), false);
  for (const [keyword, name] of [
    ['R5筆電', 'Swift Air 14吋 AI筆電(R5-330/16G/512G/W11/SFA14-61M-R8E0)'],
    ['R5筆電', '【Acer 宏碁】16吋Ryzen AI 5極致輕薄2.8K OLED AI筆電(Swift Air/SFA16-61M-R46Q/R5-340/32G/1TB/W11)'],
    ['R7桌機', '(DIY)微星平台R7八核【EFPC PRO5】電競電腦 (R7-7700/B650/RTX5060/32G D5/1TB SSD/650W)'],
    ['u7筆電', 'OLED UX3405CA-0202B255H 14吋 U7 筆電 紳士藍'],
    ['i9筆電', 'Crosshair 16 HX E14WFK-014TW 黑(i9-14900HX/16G/1TB SSD/RTX5060/W11/16)'],
    ['i7桌電', '5Cgo【權宇】華碩電競桌電 G20AJ-0021A479GXS i7-4790 16G 2T+256G 含稅會員扣5%']
  ]) assert.equal(shown(keyword, name), true, name);
  for (const [keyword, name] of [
    ['R5筆電', '【Acer 宏碁】16吋 商用筆電(Travel Mate/TMP216-41-R5N9/AMD Ryzen 7-7535U/16G/512G SSD/Win11P)'],
    ['R5筆電', '【筆記型電腦 聯想筆電】性能強勁 i7筆電 8G記憶體 128G固態硬碟 R5獨顯 電池健康82% 鍵盤全好'],
    ['R5筆電', '戴爾 DELL 外星人 Alienware m15 R6 R5 筆電鍵盤 C殼 總成 RGB背光 單鍵可調 彩色發光'],
    ['R5筆電', 'Dell 戴爾 靈越 Inspiron 14 - 7415 2-in-1 筆電 主板 AMD Ryzen 5-5500U'],
    ['i9筆電', 'i9-13980HX CPU 13代處理器 SRMEC工程版 筆電處理器 高效能運算 升級配備'],
    ['i5電腦', '【戰66高性能輕薄筆電】筆記型電腦 惠普戰66七代/六代酷睿版 高性能Ultra5辦公輕薄便攜設計'],
    ['i5電腦', 'Intel英特爾NUC迷你電腦主機微型計算機酷睿i3/i5/i7家用辦公PC機'],
    ['u7筆電', 'ThinkPad X1 Carbon Gen 13 輕薄商務筆電(Ultra7-258V/32G/1TB/2.8K OLED/W11P/Evo)【office 365組】'],
    ['R7桌機', '高畫質遊戲顯卡 R7 240 4GB 128BIT 普及版 桌機用']
  ]) assert.equal(shown(keyword, name), false, name);
  assert.deepEqual(policy.storeQueries('i7桌電'), ['i7桌電', 'Ultra7 桌電']);
  assert.deepEqual(policy.storeQueries('u7筆電'), ['u7筆電', 'Ultra7 筆電']);
  assert.ok(policy.suggestedExcludes('R5筆電').length > 0, 'precise search opens for series computers');
});

test('bare 筆電, 桌上型電腦 and 電腦 open precise search, which keeps whole computers and drops parts and accessories', () => {
  const policy = require('../public/market-search-policy');
  for (const keyword of ['筆電', '筆記型電腦', '電競筆電', '桌機', '桌上型電腦', '電腦']) assert.ok(policy.suggestedExcludes(keyword).length > 0, keyword);
  const shown = (keyword, name, precise = true) => filterSearchResults([product(name, 30000)], { keyword, precise }).length === 1;
  for (const [keyword, name] of [
    ['筆電', 'ASUS ROG Zephyrus G16 GU605MY-0078E185H-NBLO 華碩AI西風之神輕薄電競筆電/Ultra 9-185H/RTX4090 16G/32GB DDR5/2TB PCIe/W11/含ROG保護套+電競滑鼠'],
    ['筆電', '【筆電 電腦】 高刷固態 14寸筆記本 全新筆記型電腦 高刷螢幕筆電 固態硬碟電腦 手提電腦 娛樂學習本'],
    ['桌上型電腦', 'Acer Aspire XC-1785 桌上型電腦 (i3-14100/8GB DDR5/500GB SSD/300W 80PLUS/Win11/Wi-Fi 6/三年保固)'],
    ['電腦', 'ASRock華擎 DeskMini B860【準系統】LGA1851/No-OS/迷你主機(U5-225/16G/500G SSD)'],
    ['電腦', '【ASUS 華碩】16吋Copilot+PC AI筆電(VivoBook S16 S3607AA/Ultra 5-325/16G/512G SSD/W11/OLED)']
  ]) assert.equal(shown(keyword, name), true, name);
  for (const [keyword, name] of [
    ['筆電', '筆電 DDR5 8G 5600'],
    ['筆電', '美光筆電記憶體DDR4-3200 16G'],
    ['筆電', '【Acer】筆電包/羅技鼠★15.6吋R5文書筆電-星際灰(Aspire Lite/AL15-410P-R7MT/R5-3500U/8G/512G/W11)'],
    ['桌上型電腦', '【監控儲存】WD20PURX 2TB 3.5吋機械硬碟 桌上型電腦硬碟 內接硬碟 電腦擴容 監控硬碟'],
    ['桌上型電腦', '【穩定高效】金士頓DDR4 16G記憶體 2666MHz 單條 1.2V 桌上型電腦適用'],
    ['桌上型電腦', '【Ermutek 二木科技】升級版鋁合金機械彈簧桌上型電腦螢幕支架(17-32吋適用/DM-001-SW)'],
    ['桌上型電腦', '【三臺組】D410 桌上型電腦 可開機 記憶體齊全 螢幕完好'],
    ['桌上型電腦', '【雙11PC送2K螢幕】Acer Aspire TC-1775 桌上型電腦 (I5-14400/DDR5 16G/512G SSD/1T SATA3/300W/Win11)+【27型】Acer KG271U X1 電競螢幕'],
    ['電腦', '微星 MSI Cubi NUC AI+ 3MG-018BTW AI迷你準系統電腦 (Core Ultra 5 322/Intel Graphics/無記憶體 DDR5/無SSD/120W/NON-OS)'],
    ['電腦', '【PC Park】H5 筆記型散熱座 電腦散熱 適用14~15.6吋 USB供電'],
    ['電腦', 'darkFlash DLH21 粉 電腦機殼 (ITX【SFX】/Type-C/內建風扇上1/底部ARGB燈光/顯卡320mm/塔散134mm)'],
    ['筆記型電腦', '【ASUS 華碩】華碩筆記型電腦一年本地延伸保固卡(家用版/Zenbook/Vivobook適用)'],
    ['筆記型電腦', '【tomtoc】職人必備 灰 適用 15.6-16吋 非蘋果筆記型電腦'],
    ['桌機', '【可開發票】【店長優選】Dell戴爾XPS890089108920原裝桌機16GDDR42400記憶體條'],
    ['桌機', 'TH專賣® 二手聯想高配桌機電腦四核i3i5i7辦公游戲DNF LOL CF游戲小主機'],
    ['桌上型電腦', '二手良品 海力士SK Hynix 12800U 4G RAM 桌上型電腦'],
    ['桌上型電腦', '桌上型電腦,顯示卡GT620-SL-2GD3-DI-DP,良品-保固一個月']
  ]) assert.equal(shown(keyword, name), false, name);
  assert.equal(shown('電腦', 'darkFlash DLH21 粉 電腦機殼', false), true, 'a normal 電腦 search still keeps every computer product');
});

test('露天 listings are sorted into new and used by their titles', async () => {
  const ruten = name => ({ ...product(name, 6000), platform: '露天' });
  for (const [name, expected] of [
    ['二手 華碩 ASUS 筆電 i7-12700H', 'used'],
    ['全新拆機 RTX 4060 顯示卡', 'used'],
    ['全新 零件機 ASUS E510M 故障筆電', 'used'],
    ['奇機通訊【ASUS華碩】 E510M｜故障筆電｜零件機｜液晶正常', 'used'],
    ['全新 i7-8700 文書主機 8G/256G SSD', 'new'],
    ['【戰66高性能輕薄筆電】筆記型電腦 惠普戰66七代/六代酷睿版 高性能Ultra5辦公輕薄便攜設計 大學生設計剪輯官方正', 'excluded'],
    ['戴爾 OptiPlex 3967 迷你電腦 i3 i5 i7 7100 6500 7500 高效能商務機 文書辦公', 'excluded'],
    ['Lenovo T480s / i5-8250U / 8G / 256G SSD/ 14吋 文書筆電', 'used'],
    ['【 大胖電腦 】華碩 K413F 十代i7筆電/14吋/8G/M.2 SSD/獨顯/保固60天', 'used'],
    ['N95筆電 15.6吋超薄輕量 GTX1060獨顯 4GB 學生辦公本 遊戲商務筆記型電腦', 'used'],
    ['宏碁 Acer Veriton M4660G VM5E1 桌機 i3-8100 /RAM8G/SSD240GB', 'used'],
    ['ASUS Vivobook 15 i5-1235U/16G/512G 文書筆電', 'new'],
    ['華碩 電競筆電 i7-13650HX/RTX4060/16G/1TB', 'new'],
    ['現貨適用 吾空K5S i5 10300H GTX1650 15.6寸筆記本電腦顯示屏', 'new'],
    ['Intel Core i7-8700 6C12T 1151 處理器 現貨', 'new'],
    ['【原廠規格】YAMAHA機車零件FORCE155S傳動零件煞車零件該裝零件機車零組件', 'new']
  ]) assert.equal(rutenCondition(ruten(name)), expected, name);

  const used = ruten('Lenovo T480s / i5-8250U / 8G / 256G SSD/ 14吋 文書筆電');
  const fresh = ruten('ASUS Vivobook 15 i5-1235U/16G/512G 文書筆電');
  const mixed = ruten('【戰66高性能輕薄筆電】筆記型電腦 惠普戰66七代/六代酷睿版 高性能Ultra5辦公輕薄便攜設計');
  const search = condition => searchProductsWithMeta({ keyword: '筆電', platforms: 'ruten', condition }, {
    getMarketData: async () => ({ products: [used, fresh, mixed], meta: null }) });
  const all = await search('all');
  assert.deepEqual(all.data.map(item => [item.name, item.usedListing]), [[used.name, true], [fresh.name, false]]);
  assert.deepEqual((await search('used')).data.map(item => item.name), [used.name]);
  assert.deepEqual((await search('new')).data.map(item => item.name), [fresh.name]);
});

test('the price chart only uses precise single-part listings for one named part, whatever the precise switch says', async () => {
  const shop = (name, price, platform = 'PChome') => ({ name, price: String(price), platform, url: `https://example.com/${encodeURIComponent(name)}` });
  const products = [shop('Intel Core i5-14400 盒裝 10核16緒', 6290), shop('Intel i5-14400F 盒裝', 5290), shop('華碩 TUF B760M + i5-14400 主機板CPU組', 9990),
    shop('i5-14400 桌機 16G/512G', 18900, 'Momo'), shop('Intel i5-14400 盒裝處理器', 6390, 'Yahoo購物')];
  const search = (keyword, precise) => searchProductsWithMeta({ keyword, platforms: 'pchome,momo,yahoo', precise },
    { getMarketData: async () => ({ products, meta: null }), priceReferences: { newPrices: new Map(), usedPrices: new Map() } });
  const charted = result => result.data.filter(item => item.chartEligible).map(item => item.name).sort();
  const single = ['Intel Core i5-14400 盒裝 10核16緒', 'Intel i5-14400 盒裝處理器'];
  const normal = await search('i5-14400', false), precise = await search('i5-14400', true);
  assert.deepEqual(charted(normal), single);
  assert.deepEqual(charted(precise), single);
  assert.equal(normal.meta.chart.target, 'part_cpu');
  assert.ok(normal.data.length > precise.data.length, 'the switch still changes the listing cards');
  for (const keyword of ['CPU', 'i5']) {
    const result = await search(keyword, false);
    assert.equal(result.meta.chart.target, null, keyword);
    assert.deepEqual(charted(result), [], keyword);
  }

  const flags = (keyword, names) => marketChartFlags(names.map((name, i) => shop(name, 3000 + i)), { keyword });
  for (const [keyword, target, names, expected] of [
    ['R5 5600X', 'part_cpu', ['AMD Ryzen 5 5600X 盒裝', 'AMD Ryzen 5 5600 盒裝', 'R5 5600X + B550 主機板組'], [true, false, false]],
    ['RTX 5090', 'part_gpu', ['華碩 ROG RTX 5090 32G 顯示卡', '技嘉 RTX 5080 16G 顯示卡', 'RTX 5090 電競主機 i9-14900K'], [true, false, false]],
    ['DDR5 32G', 'part_ram', ['金士頓 FURY Beast DDR5 6000 32GB(16GBx2) 桌上型記憶體', '威剛 DDR5 4800 16GB 桌上型記憶體', '美光 DDR4 3200 32GB 桌上型記憶體'], [true, false, false]],
    ['DDR5 64GB', 'part_ram', ['芝奇 Trident Z5 DDR5 6400 64GB(32Gx2) 記憶體', '芝奇 Trident Z5 DDR5 6400 32GB(16Gx2) 記憶體'], [true, false]],
    ['B760M', 'part_motherboard', ['微星 PRO B760M-A WIFI DDR4 主機板', '華碩 PRIME B760-PLUS 主機板', '【C+M超值組】 華碩 TUF GAMING B760M-PLUS WIFI D4 主機板 + Intel Core i7-14700 盒裝處理器'], [true, false, false]]
  ]) {
    const result = flags(keyword, names);
    assert.equal(result.target, target, keyword);
    assert.deepEqual(result.eligible, expected, keyword);
  }
  for (const keyword of ['CPU', '顯卡', 'DDR5', '主機板', 'i5', 'DDR5-6000 CL30']) assert.equal(flags(keyword, ['DDR5 32G 記憶體']).target, null, keyword);
});

test('a normal search draws the precise chart: the other spelling feeds the chart only, and the cards stay the same', async () => {
  const shop = (name, price, platform = '露天') => ({ name, price: String(price), platform, url: `https://example.com/${encodeURIComponent(name)}` });
  const bySpelling = {
    R55600X: [shop('AMD Ryzen 5 5600X 盒裝', 4290, 'PChome'), shop('R5 5600X 電競主機 RTX4060', 25900)],
    'R5-5600X': [shop('AMD R5-5600X 散裝 處理器', 3990), shop('R5-5600X 六核心 處理器 電競主機 升級', 4100)]
  };
  const asked = [];
  const search = (precise, exclude = '') => searchProductsWithMeta({ keyword: 'R5 5600X', platforms: 'pchome,ruten', precise, exclude },
    { getMarketData: async keyword => { asked.push(keyword); return { products: bySpelling[keyword] || [], meta: null }; },
      priceReferences: { newPrices: new Map(), usedPrices: new Map() } });
  const charted = result => [...result.data, ...result.meta.chart.listings].filter(item => item.chartEligible).map(item => item.name).sort();
  const normal = await search(false);
  assert.deepEqual(asked, ['R55600X', 'R5-5600X']);
  // The cards are what the user's own spelling found, as before; the other spelling's listing only joins the chart.
  assert.deepEqual(normal.data.map(item => item.name).sort(), ['AMD Ryzen 5 5600X 盒裝', 'R5 5600X 電競主機 RTX4060']);
  assert.deepEqual(normal.meta.chart.listings.map(item => item.name), ['AMD R5-5600X 散裝 處理器']);
  // With the switch on, the page also sends the suggested exclude words.
  const precise = await search(true, '電競主機 筆記型電腦 主機板套餐 升級套餐 不含CPU 處理器空盒');
  assert.deepEqual(precise.meta.chart.listings, []);
  assert.deepEqual(charted(normal), ['AMD R5-5600X 散裝 處理器', 'AMD Ryzen 5 5600X 盒裝']);
  assert.deepEqual(charted(precise), charted(normal));
  asked.length = 0;
  await searchProductsWithMeta({ keyword: 'CPU', platforms: 'pchome', precise: false },
    { getMarketData: async keyword => { asked.push(keyword); return { products: [], meta: null }; } });
  assert.deepEqual(asked, ['CPU'], 'a keyword without a chart keeps its single store query');
});
