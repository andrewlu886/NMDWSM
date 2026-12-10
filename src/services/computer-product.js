const { extractCPU, extractGPU } = require('./hardware');
const { classifyProduct } = require('./product-classifier');
const { classifyProductCondition } = require('./product-condition');
const policy = require('../../public/market-search-policy');

function productTitle(value) {
  return String(value || '').normalize('NFKC')
    .replace(/<[^>]*>/g, ' ')
    .replace(/(?:效能同等|效能等同|效能相當|性能相當)(?:於)?\s*(?:RTX|GTX|RX)\s*\d{3,4}(?:\s*(?:Ti|SUPER|XT))?/gi, ' ')
    .replace(/(?:【[^】]*(?:加購價|加價購|加購優惠|搭購優惠)[^】]*】|\[[^\]]*(?:加購價|加價購|加購優惠|搭購優惠)[^\]]*\])/g, ' ');
}

const PC_CONTROLLER = /(?:PC|電腦|Windows).*(?:手把|手柄|搖桿|控制器|gamepad|controller)|(?:手把|手柄|搖桿|控制器|gamepad|controller).*(?:PC|電腦|Windows)/i;
const UNRELATED = /電鑽|鏈鋸|電鋸|電剪|電動工具|手持工具|電動起子|砂輪機|修剪機|吹葉機|割草機|吸塵器|掃地機|空氣清淨機|除濕機|冷氣機|冰箱|洗衣機|食物處理器|調理機|果汁機|咖啡機|電鍋|電磁爐|電腦椅|電競椅|辦公椅|人體工學椅|電腦桌(?!機|上型|電)|電競桌(?!機|上型|電)|(?<!文)書桌|升降桌|餐桌|餐椅|折疊椅|便椅|麻將|沙發|駕駛艙|運動鞋|球鞋|運動服|玩具|公仔|抱枕|造型貼紙|型號貼紙|電蚊香|蚊香液|防蚊液|捕蚊燈|驅蚊器|香料研磨|調味料|磨豆機|電動牙刷|沖牙機|吹風機|除毛機|美容儀|按摩器|按摩機|飲水機|iPhone|Galaxy|ROG\s*Phone|手機主機|手機空機|\b(?:drill|chainsaw|lawn\s*mower|vacuum\s*cleaner|refrigerator|blender|gaming\s*chair|computer\s*desk)\b/i;
const LAPTOP = /筆電|筆記型|laptop|notebook|macbook|chromebook|電競本/i;
// Laptop-only product lines, which decide desktop or laptop once a title is known to be a whole computer
// ('Crosshair 16 HX (i9-14900HX/16G/1TB SSD/RTX5060)' never says 筆電).
const LAPTOP_LINES = /Crosshair|Katana|Cyborg|Stealth\s*\d|Raider|Vector\s*\d|Sword\s*\d|Pulse\s*\d|Prestige\s*1\d|Summit\s*\d|Predator\s*Helios|\bPHN?\d{2}|Nitro\s*V\b|\bANV?\d{2}|Swift\s*(?:Go|Air|Lite|X|\d)|TravelMate|Aspire\s*(?:Lite|Go|Vero|Spin)|Zephyrus|ROG\s*(?:Strix\s*(?:G\d{2}|SCAR)|Flow)|TUF\s*Gaming\s*[AF]\d{2}|Vivobook|Zenbook|ExpertBook|ThinkPad|ThinkBook|IdeaPad|Yoga\s*(?:Slim|Book|Pro)|EliteBook|ProBook|ZBook|OmniBook|Galaxy\s*Book|\bgram\b|Razer\s*Blade|Surface\s*Laptop/i;
function isLaptop(text) { return LAPTOP.test(text) || LAPTOP_LINES.test(text); }
const DESKTOP = /桌機(?!散片|用|CPU|處理器)|(?<!適用(?:於)?)桌上型電腦(?![電腦\s]*(?:處理器|CPU|顯卡|顯示卡|遊戲處理器|電競3D|用))|桌上型主機|套裝主機|電競主機|文書主機|商用主機|桌電|桌上電腦|電腦主機|主機電腦|套裝電腦|電腦套裝|迷你(?:電腦|桌機)|mini\s*pc|desktop(?:\s*pc)?|個人電腦|all[- ]?in[- ]?one|一體成型電腦|工作站|伺服器|工控機|\b(?:imac|mac\s*mini|mac\s*studio)\b/i;
const HARDWARE = /電腦|筆電|筆記型|顯示卡|顯卡|處理器|主機板|記憶體|硬碟|固態|機殼|散熱|水冷|螢幕|顯示器|鍵盤|滑鼠|網卡|路由器|交換器|電源供應器|\b(?:cpu|gpu|ssd|hdd|ram|ddr[3-6]|psu|nvme|geforce|radeon|ryzen|xeon|threadripper|thinkpad|zenbook|vivobook|ideapad|motherboard|monitor|keyboard|mouse|router|nas)\b/i;
const GPU_FAN_ACCESSORY = /顯(?:示)?卡(?:專用|替換|更換)?(?:散熱)?(?:器)?風扇|繪圖卡(?:專用|替換|更換)?(?:散熱)?(?:器)?風扇/i;
const PUBLICATIONS = /電子書|有聲書|紙本書|電子(?:紙)?閱讀器|(?:電腦|筆電|筆記型電腦|主機板|顯示卡).*?(?:書籍|維修手冊|選購指南)|\b(?:e[- ]?books?|e[- ]?readers?|kindle|kobo)\b|\b(?:guide|guidebook|handbook|blueprint|paperback|hardcover)\b|\bfor\s+(?:power\s+)?(?:users|beginners|dummies)\b/i;
// Card brackets, face plates and power connectors are sold under the card's model name.
// A board sold '附擋板' (with its I/O shield) is still a board.
// Support brackets ('千斤頂', '托架'), angled power adapters (also mistyped '12vwr'), repaint services.
const GPU_HARDWARE_ACCESSORY = /(?<!附(?:贈)?)(?:擋板|擋片|档板|档片|檔板)|[面靣]板帶風扇|(?<!附)(?<!附贈)(?:12V\s*-?\s*HPWR|12V-2x6)[^，,]{0,12}(?:連接器|電纜|線材|延長線|轉接線|彎頭)|(?:連接器|電纜|彎頭)[^，,]{0,12}12V\s*-?\s*HPWR|顯(?:示)?卡(?:支架|支撐|托架|千斤頂)|千斤頂|防(?:壓)?彎托架|支撐托架|防下垂|12\s*V\s*[HW]{0,2}\s*(?:PWR|WR)[^，,]{0,12}(?:轉接|轉換|直角|彎頭)|(?:90|180)\s*度[^，,]{0,10}轉接頭|直角轉接頭|改色|噴塗|客製塗裝|個性定制/i;
// Intel and AMD desktop chipsets as written in board names (H610M, B760M, X670E). Arc B570/B580 are cards, not chipsets.
const CHIPSET = /(?<![A-Za-z0-9])(?:H(?:110|170|270|310|370|410|470|510|610|670|770|810)|B(?:150|250|350|360|365|450|460|550|560|650|660|760|840|850|860)|Z(?:170|270|370|390|490|590|690|790|890)|X(?:370|470|570|670|870)|A(?:320|520|620))[A-Z]?(?![0-9])/i;
const BUNDLE_LINK = /套裝|討裝|套餐|組合|[+＋]|搭|加購/;
const GPU_COMBO = /(?:顯示卡|顯卡|RTX|GTX|RX)[^+＋]*[+＋][^+＋]*(?:SSD|固態|記憶體|(?<!G)DDR[345]|M\.2|電源|PSU|機殼|螢幕)/i;
// Spec lists that only a complete computer carries: memory size, storage size, operating system, 'xx主機/電腦'.
const SYSTEM_RAM = /\d{1,3}\s*G(?:B)?\s*(?:記憶體|RAM)|(?:記憶體|RAM)\s*\d{1,3}\s*G|(?<!G)DDR[345]\s*-?\s*\d{1,3}\s*G(?:B)?(?![\d/／-])|\d{1,3}\s*G(?:B)?\s*(?<!G)DDR[345]/i;
const SYSTEM_STORAGE = /\d+(?:\.\d+)?\s*(?:G|T)B?\s*(?:[+＋]\s*\d+(?:\.\d+)?\s*(?:G|T)B?\s*)?(?:SSD|固態|M\.2|NVMe|HDD|硬碟)|(?:SSD|固態硬碟)\s*\d+\s*(?:G|T)/i;
const SYSTEM_OS = /Win(?:dows)?\s*1[01]|\bW1[01][PHS]?\b|作業系統/i;
// '桌上型電腦 CPU處理器' and '電競電腦 顯卡升級' describe where a part goes, not a computer for sale.
const SYSTEM_NOUN = /(?<!(?:適用|支援|適合|相容|用於|for)[^，,\s]{0,6})(?:主機|電腦)(?!\s*(?:CPU|處理器|顯(?:示)?卡))(?=$|[\s/／|｜】\]）)(（，,!！~])/i;
const CPU_MENTION = /i[3579]\s*處理器|Ryzen\s*[3579]|Core\s*Ultra|\bU[579]\s*\d{3}/i;

function isWholeSystem(text, found) {
  const cpu = found.some(m => m.category === 'part_cpu') || CPU_MENTION.test(text);
  const gpu = found.some(m => m.category === 'part_gpu');
  const specs = [SYSTEM_RAM.test(text), SYSTEM_STORAGE.test(text), SYSTEM_OS.test(text), cpu && gpu].filter(Boolean).length;
  // '(U7-265K/Z890/32G D5/500G_M.2)': a memory/storage spec list only a computer carries.
  return specs >= 2 || (cpu && SPEC_SLASH.test(text))
    || (SYSTEM_NOUN.test(text) && (specs >= 1 || (found.length > 0 && !/顯(?:示)?卡|繪圖卡/.test(text))));
}

// Words and product lines that only name complete computers ('腦主'/'遊戲主' are common garbled forms of 電腦主機).
const WHOLE_WORDS = /整機|整套|半套|全套|主機一套|一套主機|文書機|電競機(?!箱|殼)|電玩機|商務機|繪圖機|創作機|組裝機|組裝電腦|工作站(?!用?顯卡|級顯卡)|腦主(?!板)|遊戲主(?!機板|板)/;
// Acer's Nitro desktops and laptops carry a series code; Sapphire NITRO+ and Acer Nitro graphics cards do not.
// Lenovo's 拯救者 (Legion) are desktops and laptops.
const PC_LINES = /Aspire|Nitro\s*(?:N\d{2}|V\s*\d{0,2}|5)\b|Veriton|Altos|ProDesk|EliteDesk|OptiPlex|ThinkCentre|IdeaCentre|DeskMini|Infinite\s*S3|DP180|TC-\d{3,4}|N50-\d{3}|拯救者/i;
const BOARD_WORDS = /主機板|主機版|煮機版|主板|主版|煮版|煮板|主扳/;
// A free gift ('*送 全漢 650W', '加贈 散熱膏') keeps the listing as the part itself, so gift clauses are
// left out before checking for bundles and computer specs. A card listed with a PSU ('/600W PSU') or
// several units in one price ('(2入)') is still a bundle.
const GIFT_CLAUSE = /[+＋]?\s*[*＊]?(?:加贈|附贈|搭送|贈送|贈品|郵送|[送贈])[^，,|｜【】]*/g;
const PSU_ALONG = /\/\s*\d{3,4}\s*W\s*(?:PSU|電源)/i;
const MULTI_UNIT = /[（(]\s*[2-9]\s*入\s*[)）]|(?<![風扇\d])[2-9]入組|兩入|二入/;
// Laptops; a laptop part ('筆電記憶體', '筆電用 SSD') is not one.
const LAPTOP_PART = /(?:筆電|筆記型(?:電腦)?)(?:專用|用)?\s*(?:記憶體|RAM|SSD|硬碟|電池|充電器|變壓器|散熱|包|鍵盤|螢幕|面板|支架)/;
// 'i5-14400F+希捷 4TB 硬碟': a CPU sold with another product.
const CPU_COMBO = /(?:i[3579]|Ryzen|\bR[3579]|CPU|處理器)[^+＋]*[+＋][^+＋]*(?:硬碟|HDD|SSD|固態|記憶體|(?<!G)DDR[345]|主機板|主板|顯示卡|顯卡|電源|機殼|散熱器|水冷)/i;
// HP Integrity rx6600 server parts and power adapters share names with Radeon cards.
const SERVER_OR_ADAPTER =/伺服器|服務器|務器|Interconnect|Midplane|記憶體板|AB46\d-|適配器|Cooling\s*Fan|\bHP\s*(?:Integrity\s*)?rx\s*\d{4}/i;
// Parts that do not work. Flawed but working parts ('缺陷處理器', '記憶體單通道') stay in results.
const DEFECTIVE = /壞件|壞的|壞顯卡|真U壞|故障|不良品|零件機|點不亮|嚸不亮|不開機|無法開機/;
// The listed price is not the asking price: '可議價', '詢價', '私聊', '留言', '聯系掌櫃'. '不議價' is a fixed price.
const NEGOTIABLE = /(?<![不免拒])議價|詢價|報價|面議|私聊|私訊|聊一聊|留言|聯[系繫]|掌櫃|洽詢|[咨諮]詢|來電/;
const LAPTOP_BAGS = /筆電包|電腦包|後背包|旅行背包|旅行袋|行李箱|(?:筆電|筆記型電腦).*(?:保護套|保護包|皮套|內膽包|收納包)|\b(?:laptop\s*(?:bag|sleeve)|backpack)\b/i;

// Part searches by spec. The listing must be that one part: not a bundle, several units, a whole computer,
// an external drive or an accessory, and every spec in the keyword must be the listing's only value
// ('DDR5 32G' takes one 32G stick or a 16G×2 kit, not a '16G/32G' choice).
const PART_EVIDENCE = {
  part_psu: /電源|PSU|power\s*supply|供應器|電供|\d{3,4}\s*W\b|金牌|白金|銅牌|80\s*(?:\+|plus)/i,
  part_ram: /DDR[345]|記憶體|內存|\bRAM\b|DIMM/i,
  part_motherboard: /./,
  part_ssd: /SSD|固態|NVMe|M\.2|PCIe/i,
  part_hdd: /硬碟|硬盤|硬蝶|映盤|HDD|\d{4}\s*轉|rpm|NAS|監控|3\.5\s*吋/i,
  storage: /SSD|固態|NVMe|M\.2|硬碟|硬盤|硬蝶|HDD|\d{4}\s*轉/i
};
const SSD_WORDS = /SSD|固態|NVMe|M\.2|PCIe/i;
const EXTERNAL_DRIVE = /行動硬碟|行動固態|移動硬碟|移動固態|外接|隨身|portable|my\s*passport|one\s*touch|expansion|elements|storejet|rugged|game\s*drive|g-drive|armoratd|canvio/i;
const PART_ACCESSORY = /模組線|套線|延長線|轉接線|編織線|(?<![附含送])電源線|轉接頭|轉接卡|轉接板|測試器|啟動器|跳線|支架|托架|硬碟盒|硬碟架|抽取盒|防塵|貼紙|空盒|說明書|螺絲/;
const PART_BUNDLE = /[+＋]|組合|套餐|(?<!記憶體|內存)套裝|超值組|優惠組|搭(?!配|載)|[2-9]\s*入|兩入|二入|[2-9]\s*件組|\d\s*Bay|NAS\s*主機|網路儲存伺服器/i;
const OTHER_GOODS = /相機|隨身聽|\bMP[34]\b|手機|平板|iPad|掌機|手錶|一體機|all[- ]?in[- ]?one|\bimac\b|mac\s*mini/i;
const SPEC_SLASH = /\d{1,3}\s*G(?:B)?(?:\s*[+＋]\s*\d{1,3}\s*G(?:B)?)?\s*(?:D[345]|DDR[345])?\s*[/／]\s*\d+(?:\.\d+)?\s*(?:G|T)|\d+\s*(?:G|T)B?\s*(?:SSD|HDD|M\.2)?\s*[/／]\s*\d{1,3}\s*G(?:B)?(?![\w])/i;
// Server and industrial supplies: 'HP DL380 G8 750W', 'DPS-750AB', '12V 62A'.
const SERVER_PSU = /\bDPS-\d|HSTNS|\bDL\d{3}|\bG[89]\b|Gen\s*[89]\b|工控|交換式|\b12\s*V\s*\d+\s*A/i;
const SUPPORT_WORDS = /支持|支援|之池|兼容|相容|適用|for\b/i;
const TIERS = /^(?:pro|plus|max|ultra|elite|lite|evo|se|shift)/;
// Server memory ('ECC REG', 'RDIMM', '2Rx4 PC4-2933Y', garbled '四福氣' for 伺服器) and ruined parts.
const SERVER_RAM = /ECC|\bREG\b|RDIMM|LRDIMM|[248]Rx4|PC4-\d{4}[A-Z]{0,2}Y|四福氣|輻務器/i;
const RUINED = /泡水|報廢/;
// A lone '伺' is 伺服器 or 伺服電機 cut short: '拆松下伺850W' is a servo motor, '伺器內' server memory.
const SERVO_OR_SERVER = /伺(?!服器)/;
// Memory chips ('海力士顆粒', '三星 B-die') are not the maker of the stick.
const MEMORY_CHIPS = /(?:海力士|hynix|三星|samsung|美光|鎂光|micron)\s*\S{0,3}?(?:顆粒|顆|die)/gi;
// Test readings ('讀寫:1080GB/1379G', '讀:7450M/寫:6900M') are neither sizes nor a computer's spec list.
const READINGS = /(?:讀寫|讀取|寫入|讀|寫)\s*[:：]?\s*[\d.]+\s*(?:GB|G|MB|M)?(?:\s*[/／]\s*(?:(?:讀|寫)\s*[:：]?\s*)?[\d.]+\s*(?:GB|G|MB|M)?)*/g;

function partWholeSystem(value, found) {
  const text = value.replace(new RegExp(BOARD_WORDS.source, 'g'), ' ');
  if (SPEC_SLASH.test(text) || WHOLE_WORDS.test(text) || PC_LINES.test(text) || OTHER_GOODS.test(text)) return true;
  if (found.some(m => m.category === 'part_cpu') && found.some(m => m.category === 'part_gpu')) return true;
  if (LAPTOP.test(text) && !/(?:筆電|筆記型(?:電腦)?|筆記本)\s*(?:專用|用|適用|升級|記憶體|RAM|SSD|硬碟|硬盤|硬蝶|映盤|內存|固態)|(?:適用|支援|相容)[^，,]{0,8}(?:筆電|筆記型)/i.test(text)) return true;
  return [SYSTEM_RAM.test(text), SYSTEM_STORAGE.test(text), SYSTEM_OS.test(text)].filter(Boolean).length >= 2;
}

// Cross-border titles glue the specs: 'DDR5600032G' is DDR5 6000 32G, 'DDR532G4800' DDR5 32G 4800.
function unglueRam(text) {
  return text.replace(/DDR([345])\s*-?\s*(\d{4})(\d{1,3})\s*G/gi, 'DDR$1 $2 $3G').replace(/DDR([345])(\d{1,3})\s*G/gi, 'DDR$1 $2G')
    .replace(/(\d{1,3})\s*G(?:B)?(?=\d{4}(?!\d)|[12]R[x×])/gi, '$1G ')
    // A kit glued to its speed: '16Gx23600' is 16G×2 at 3600.
    .replace(/(\d{1,3})\s*G(?:B)?\s*([x×*])\s*([2-8])(?=\d{4}(?!\d))/gi, '$1G$2$3 ');
}

function ramSizes(text) {
  const sizes = new Set();
  const rest = unglueRam(text).replace(/(?:兩|二|2)\s*條\s*(\d{1,3})\s*G(?:B)?/g, '$1Gx2')
    .replace(/(\d{1,3})\s*G(?:B)?\s*[x×*]\s*([2-8])(?!\d)|([2-8])\s*[x×*]\s*(\d{1,3})\s*G(?:B)?/gi, (all, a, b, c, d) => { sizes.add(a ? a * b : c * d); return ' '; });
  for (const m of rest.matchAll(/(?<![\d.])(\d{1,3})\s*G(?:B)?(?![a-z\d])/gi)) sizes.add(Number(m[1]));
  return sizes;
}

function storageSizes(text) {
  const sizes = new Set();
  // Link speeds ('6Gb/s') and test readings are not sizes.
  const rest = text.replace(/\d+\s*Gb(?:ps|\/s)/gi, ' ').replace(READINGS, ' ');
  for (const m of rest.matchAll(/(?<![\d.])(\d+(?:\.\d+)?)\s*(TB?|GB?)(?!(?!ssd|hdd|nvme)[a-z\d])/gi)) {
    const gb = Number(m[1]) * (/^t/i.test(m[2]) ? 1000 : 1);
    if (gb >= 100) sizes.add(gb);
  }
  return sizes;
}

function partWatts(text) {
  const watts = new Set([...text.matchAll(/(?<![\d.])(\d{3,4})\s*W(?![a-z\d])/gi)].map(m => Number(m[1])));
  for (const m of text.matchAll(/(?<=[A-Za-z]-?)(\d{3,4})(?=[a-z]?(?![a-z\d]))/gi)) {
    if (m[1] % 50 === 0 && m[1] >= 300 && m[1] <= 2000) watts.add(Number(m[1]));
  }
  return watts;
}

function chipsets(text) {
  return new Set([...text.matchAll(policy.chipsetPattern())].map(m => (m[1] + (m[2] || '')).toUpperCase()));
}

// The keyword's product lines and specs, whatever kind of listing it is.
function partSpecMatches(value, target) {
  const flat = policy.partText(value);
  const text = target.phrases.filter(phrase => /\d$/.test(phrase)).reduce((result, phrase) =>
    result.replace(new RegExp(`${phrase.split('').map(c => c.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('[\\s_-]*')}(?=\\d)`, 'gi'), '$& '), value);
  for (const phrase of target.phrases) {
    let at = flat.indexOf(phrase);
    if (at < 0) return false;
    const lead = (phrase.match(/^[a-z]+/) || [])[0];
    if (lead && (new RegExp(`${lead}[a-z0-9]*/$`).test(flat.slice(0, at)) || flat.startsWith(`/${lead}`, at + phrase.length))) return false;
    // 'IronWolf' is not 'IronWolf Pro'.
    while (at >= 0) {
      const tier = flat.slice(at + phrase.length).match(TIERS);
      if (tier && !target.phrases.some(p => p.includes(tier[0]))) return false;
      at = flat.indexOf(phrase, at + 1);
    }
  }
  // Corsair's SHIFT models name the variant before the model too ('RMx shift Series RM1000x').
  if (target.makers.includes('corsair') && flat.includes('shift') && !target.phrases.some(phrase => phrase.includes('shift'))) return false;
  if (!target.phrases.length && target.brands.length && !target.brands.some(brand => flat.includes(brand))) return false;
  // A listing that names only other makers is another product ('佰維 NV3500' for 'NV3').
  const makers = policy.partBrands(value);
  if (target.makers.length && makers.size && !target.makers.some(maker => makers.has(maker))) return false;
  const { spec } = target;
  if (spec.ddr) {
    const gens = new Set([...text.matchAll(/DDR\s*-?\s*([345])/gi)].map(m => m[1]));
    if (gens.size !== 1 || !gens.has(spec.ddr)) return false;
  }
  if (spec.ramGb) { const sizes = ramSizes(text); if (sizes.size !== 1 || !sizes.has(spec.ramGb)) return false; }
  if (spec.speed && !new RegExp(`(?<!\\d)${spec.speed}(?!\\d)`).test(unglueRam(text))) return false;
  if (spec.storageGb) { const sizes = storageSizes(text); if (sizes.size !== 1 || !sizes.has(spec.storageGb)) return false; }
  if (target.category === 'part_psu') {
    const watts = partWatts(text);
    if (watts.size > 1 || (spec.watt && !watts.has(spec.watt))) return false;
  }
  if (spec.chipset) {
    // 'B760M ... Intel B760' names one board; 'B760M/H610M' or 'B760M-ITX/B760I' are two.
    const chips = [...chipsets(text)];
    const number = spec.chipset.slice(0, 4);
    if (!chips.includes(spec.chipset) || chips.some(chip => chip.slice(0, 4) !== number || (chip.length > 4 && chip !== spec.chipset))) return false;
  }
  return true;
}

function matchesPartSearch(name, target, precise) {
  if (!partSpecMatches(name, target)) return false;
  if (!precise) return true;
  if (isUnrelatedProduct(name.replace(/PS[45]|PlayStation\s*[45]/gi, ' ')) || DEFECTIVE.test(name) || NEGOTIABLE.test(name) || SERVER_OR_ADAPTER.test(name) || RUINED.test(name)) return false;
  if ((target.category === 'part_ram' && SERVER_RAM.test(name)) || (target.category === 'part_psu' && SERVER_PSU.test(name)) || SERVO_OR_SERVER.test(name)) return false;
  // '出售西數和希捷2TB硬盤，有WD Blue、Seagate…' offers several makers' drives.
  if (policy.partBrands(name.replace(MEMORY_CHIPS, ' ')).size >= 2) return false;
  const text = name.replace(/(?<=[一-鿿])\s+(?=[一-鿿])/g, '');
  // '希捷+BarraCuda+2TB+3.5寸' uses '+' for spaces. '80+ 金牌', '8200+ OC', '6+1+1相', '3+1年保', '16G+16G',
  // 'Wi-Fi 6E+BT' and 'NITRO+' are not bundles.
  const spaced = (text.match(/[+＋]/g) || []).length >= 3 && !/\s/.test(text.trim()) ? text.replace(/[+＋]/g, ' ') : text;
  let core = spaced.replace(GIFT_CLAUSE, ' ').replace(READINGS, ' ')
    .replace(/NITRO\+|80\s*[+＋]|(?<=\d)\s*[+＋](?=\s|$|[,，)）|｜])|(?<=\d\s*(?:[GT]B?)?)\s*[+＋]\s*(?=\d)|[+＋]\s*(?=BT|藍牙|bluetooth|無線|wi-?fi|MHz)/gi, ' ');
  if (target.category === 'part_ram') core = core.replace(/套裝|套條/g, ' ');
  const found = policy.models(text);
  if (PART_BUNDLE.test(core) || MULTI_UNIT.test(core) || PART_ACCESSORY.test(core) || partWholeSystem(core, found)) return false;
  const category = target.category;
  if (!target.phrases.length && !PART_EVIDENCE[category].test(text)) return false;
  if (['part_ssd', 'part_hdd', 'storage'].includes(category) && EXTERNAL_DRIVE.test(text)) return false;
  if (category === 'part_hdd' && SSD_WORDS.test(text)) return false;
  if (category !== 'part_motherboard' && BOARD_WORDS.test(text.replace(new RegExp(`(?:支持|支援|兼容|相容|適用)[^，,]{0,12}(?:${BOARD_WORDS.source})`, 'g'), ' '))) return false;
  if (found.length && !SUPPORT_WORDS.test(text)) return false;
  return true;
}

// '+27型螢幕★', '+Office2024★', '+1TB外接SSD★': a computer sold with something else.
// Also '+1TB SSD★', 'Office2024★', '微軟M365組★', '65W快充組★', '筆電包/羅技鼠★' and Windows sold along ('隨機版(組合)').
const PC_ADDON = /[+＋]\s*[^+＋/()（）]{0,16}(?:螢幕|顯示器|Office|M365|微軟|外接|鍵盤|滑鼠|鍵鼠|耳機|喇叭|印表機|電競椅)|^[^(（]*?(?<![SA])[+＋][^+＋/()（）★]{1,16}★|(?:螢幕|顯示器|鍵盤|滑鼠|鍵鼠|鼠|耳機|喇叭|手把|Office\s*\d{0,4}|M365|快充|充電器|筆電包)[^★(（]{0,4}★|隨機版|[(（]組合[)）]|多規|規格任選/i;

// Precise computer searches also leave out what is not one ready computer: a part named for computers
// ('筆電記憶體', '桌上型電腦硬碟', '筆電 主板', '桌機處理器', '桌上型電腦適用'), a barebone ('準系統'), several
// versions ('七代/六代'), several units ('三臺組') and a computer sold with a monitor ('+【27型】', '送2K螢幕').
// A title with both a memory and a storage size is a computer whatever else it names.
// Also accessories and services sold for computers ('適用13-14吋筆記型電腦', '筆電架', '延伸保固卡'), boards and
// cases, memory sticks ('16GDDR42400') and English part titles ('Desktop Processor'). '電池健康96%' and
// '鍵盤全好' describe a used laptop.
const PC_PART = /(?:筆電|筆記型(?:電腦)?|筆記本|桌機|桌上型電腦|電腦)\s*(?:專用|適用|用|升級)?\s*(?:記憶體|內存|DDR[345]|硬碟|硬盤|SSD|固態硬碟|電源|鍵盤(?!全好|正常|完好|功能)|風扇|主機?板|散熱|電池(?!健康|續航|狀況|狀態|約?\d)|充電器|變壓器|處理器|CPU|顯(?:示)?卡|配件|(?:螢幕)?支架|外殼|[A-D]殼|箱子|空盒|包裝盒)|(?:筆電|筆記型電腦|桌機|桌上型電腦|電腦)\s*(?:專用|適用)|^\s*適用|(?:適用|相容|支援)(?:於)?[^，,。/]{0,16}(?:筆電|筆記型電腦|筆記本|桌機|桌上型電腦)|保固卡|延伸保固|保固服務|Premium\s*Care|筆電架|(?:散熱|增高|摺疊|折疊|升降)\s*支?架|托架|主機架|收納(?:袋|包|架)|掃描槍|機箱|主機板|主機版|主板|記憶體?條|\d{1,3}\s*G(?:B)?\s*DDR[345]\s*-?\s*\d{4}|(?:desktop|laptop|notebook)\s*(?:processor|cpu)/i;
// Several configurations: 'i3i5i7', 'i5/i7', '七代/六代', '7代8代可選'.
const PC_NOT_READY = /i([3579])\s*[/／、]?\s*i(?!\1)[3579]|[一二三四五六七八九十\d]+代\s*[/／、]?\s*[一二三四五六七八九十\d]+代|代[^,，]{0,3}可選|[二兩三四五六七八九十2-9]\s*[台臺]\s*組|[+＋]\s*【?\s*\d{2}(?:\.\d)?\s*(?:型|吋)|送[^,，】]{0,6}螢幕|(?:附|含|[+＋])\s*(?:微軟\s*)?(?:office|M365)|(?:office|M365)\s*\d{0,4}\s*組/i;

// Accessories that come in the box ('含ROG保護套+電競滑鼠') or free ('獨家送羅技鼠★') are not add-ons; a storage
// word before a computer word describes the computer ('固態硬碟筆電', '固態硬碟機'). A barebone the seller fitted
// out ('DeskMini【準系統】(U5-225/16G/500G SSD)') is a computer.
function notOneComputer(name) {
  const addons = name.replace(/含(?![^/,，【】()（）]{0,16}螢幕)[^/,，【】()（）]{0,16}/g, ' ').replace(/(?:加贈|附贈|搭送|贈送|[送贈])[^★,，|｜【】]{0,12}★/g, ' ');
  if (PC_ADDON.test(addons) || PC_NOT_READY.test(name)) return true;
  // Several graphics cards ('R5 7500F/RTX4060TI/RTX3060顯卡') are several configurations, or a card listing.
  if (new Set(policy.models(name).filter(m => m.category === 'part_gpu').map(m => m.model)).size > 1) return true;
  const text = name.replace(/(?:固態硬碟|固態|SSD|硬碟)(?=\s*(?:筆電|筆記|電腦|機|本))/gi, ' ');
  const sized = SPEC_SLASH.test(text) || (SYSTEM_RAM.test(text) && SYSTEM_STORAGE.test(text));
  return (/準系統|barebone/i.test(text) && !sized) || (PC_PART.test(text) && !sized);
}

// A precise search for computers in general ('筆電', '桌上型電腦') wants something only a computer listing
// carries: a processor or graphics card model (card listings are already parts by now), a storage size or OS, a
// screen size, or a computer line. Used part listings that end in a computer word ('海力士 12800U 4G RAM 桌上型電腦',
// '桌上型電腦,顯示卡GT620') have none.
const CPU_WORDS = /酷睿|銳龍|Ryzen|Celeron|Pentium|Athlon|Xeon|\bE3-\d|\bN(?:95|97|100|150|200|300|305|4020|4500|5095|5105|6000)\b|Core\s*[3579]|\bC[3579](?:-?\d{3})?\b|Snapdragon|MediaTek|Kompanio|Apple\s*M\d|\bM[1-5]\s*(?:Pro|Max|Ultra)?\s*(?:晶片|chip)|GB10|\d+\s*核|[一二三四五六七八九十廿]+核/i;
function namesComputer(name) {
  return policy.series(name).size > 0 || policy.models(name).length > 0 || CPU_WORDS.test(name)
    || SYSTEM_OS.test(name) || SYSTEM_STORAGE.test(name) || SPEC_SLASH.test(name) || /\d{2}(?:\.\d)?\s*(?:吋|寸|英寸|inch)/i.test(name)
    || LAPTOP_LINES.test(name) || PC_LINES.test(name) || WHOLE_WORDS.test(name)
    || /迷你(?:電腦|主機|桌機)|醚擬電腦|mini\s*pc|套裝電腦|MacBook|iMac|Mac\s*mini|Chromebook|Surface/i.test(name);
}

// 露天 sells new and used goods side by side, so each listing is judged by its title: '零件機' is always used,
// then the used words, then '全新'. A computer listing offering several configurations ('七代/六代', 'i5/i7') is
// keyword stuffing and is dropped; one built on parts older than Intel 12th gen (Ryzen 4000), DDR3 or a card below
// the RTX 3050 is used. Replacement screens and other parts naming a laptop's spec are not computers.
const MIXED_CONFIGS = /i([3579])\s*[/／、]?\s*i(?!\1)[3579]|[一二三四五六七八九十\d]+代\s*[/／、]?\s*[一二三四五六七八九十\d]+代|代[^,，]{0,3}可選/i;
const LAPTOP_SCREEN = /屏幕|顯示屏|螢幕更換|[(（]LCD[)）]|面板更換/i;
const CHINESE_GENERATIONS = { 二: 2, 三: 3, 四: 4, 五: 5, 六: 6, 七: 7, 八: 8, 九: 9, 十: 10, 十一: 11 };
function olderIntel(text) {
  for (const [, digits] of text.matchAll(/i[3579]\s*[-－ ]?\s*(\d{4,5})(?!\d)/gi)) {
    // 'i7-8750H' is 8th gen, 'i5-1135G7' and 'i5-10400' are 11th and 10th.
    const generation = digits.length === 5 || digits[0] === '1' ? Number(digits.slice(0, 2)) : Number(digits[0]);
    if (generation >= 2 && generation < 12) return true;
  }
  for (const match of text.matchAll(/(?:i[3579]|intel|英特爾|酷睿|core)[^,，/／]{0,6}?(\d{1,2}|十一|[二三四五六七八九十])\s*代|(\d{1,2}|十一|[二三四五六七八九十])\s*代\s*(?:i[3579]|intel|英特爾|酷睿|core)/gi)) {
    const word = match[1] || match[2];
    const generation = CHINESE_GENERATIONS[word] || Number(word);
    if (generation >= 2 && generation < 12) return true;
  }
  return false;
}
function olderSpec(text) {
  return olderIntel(text)
    || /(?:ryzen|銳龍|\bR)\s*[3579]\s*[-－ ]?\s*[1-4]\d{3}(?!\d)/i.test(text)
    || /(?:LP)?DDR\s*[123](?!\d)|\bD3L?\b/i.test(text)
    || /\bGTX?\s*-?\s*\d{3,4}|\bRTX\s*-?\s*20[5-8]0|\bRX\s*-?\s*(?:[4-5]\d{2}|5[5-7]00)(?!\d)|\bMX\s*-?\s*[1-4][1-5]0\b|\bR[79]\s*\d{3}\b/i.test(text);
}
function rutenCondition(item) {
  const name = productTitle(item?.name || item?.title);
  if (/零件機(?![械車油])/.test(name) || /二手|拆機|中古/.test(name)) return 'used';
  if (['used', 'conflict'].includes(classifyProductCondition(item))) return 'used';
  if (/全新/.test(name.replace(/非全新|幾乎全新/g, ''))) return 'new';
  const label = classifyComputerProduct(name).label;
  const computer = /^whole_(?:laptop|desktop)$/.test(label) && !PC_PART.test(name) && !LAPTOP_SCREEN.test(name);
  if (computer && MIXED_CONFIGS.test(name)) return 'excluded';
  return computer && olderSpec(name) ? 'used' : 'new';
}

function isUnrelatedProduct(name) {
  const text = productTitle(name)
    .replace(/(?:支援|適用|相容|連接)\s*(?:Apple\s*)?(?:iPhone|Galaxy)[a-z0-9]*/gi, '')
    .replace(/球鞋造型(?=電腦主機|機殼)/g, '')
    .replace(/公仔(?:平臺|平台|展示架)/g, '')
    .replace(/(?:附贈|贈送|加贈)\s*電子書(?!閱讀器)/g, '');
  if (UNRELATED.test(text) || PUBLICATIONS.test(text) || /^(?:.{0,20})手機(?:\s*\d+\s*GB)?$/i.test(text.trim())) return true;
  if (PC_CONTROLLER.test(text)) return false;
  if (/掌上遊戲機|Switch\s*(?:2|OLED|主機|電光)|Nintendo|任天堂|PlayStation|Xbox|\bPS[1-5]\b/i.test(text)) return true;
  const found = policy.models(text);
  return /遊戲主機(?!\s*(?:獨立)?顯(?:示)?卡)/.test(text) && !(found.some(m => m.category === 'part_cpu') && found.some(m => m.category === 'part_gpu'));
}

function classifyComputerProduct(name, predict = classifyProduct) {
  const text = productTitle(name);
  if (!text.trim() || isUnrelatedProduct(text)) return { label: 'not_pc', score: 1, source: 'rule' };
  const prediction = predict(text);
  const rule = label => ({ label, score: 1, source: 'rule' });
  const found = policy.models(text);
  // Explicit product/compatibility language wins over model names mentioned in the title.
  if (PC_CONTROLLER.test(text)) return rule('accessory_controller');
  if (LAPTOP_BAGS.test(text.replace(/(?:附贈|贈送|加贈|含|附)[^/,，【】()（）]{0,12}?(?:筆電包|電腦包|後背包|旅行背包|保護套|保護包|皮套|內膽包|收納包)/g, ''))) return rule('accessory');
  if (GPU_FAN_ACCESSORY.test(text) || GPU_HARDWARE_ACCESSORY.test(text) || /不含\s*(?:CPU|處理器|顯卡|顯示卡)|(?:處理器|CPU|顯卡|顯示卡)空盒|顯卡支架|主機(?:托架|支架)|(?:顯卡|RTX|GTX|RX).*?(?:延長線|轉接線|替換風扇)/i.test(text)) return rule('accessory');
  // '橵惹器'/'櫥惹器' are garbled 散熱器 on cross-border listings.
  if (/散熱器|[橵櫥]惹器|塔式散熱|CPU\s*塔散|水冷頭|誰稜頭|替換散熱風扇|CPU\s*散熱風扇/i.test(text)
    && !/附(?:贈)?(?:原廠)?散熱器|含原廠散熱器/.test(text)) return rule('part_cooling');
  // Bundle and computer checks read the title without its free-gift clauses.
  const core = text.replace(GIFT_CLAUSE, ' ');
  if (/主機板(?:組合|套餐)|升級套餐|CPU主板組合|(?:搭|加|\+).*主機板|跨類.*套餐|(?:顯示卡|顯卡).*加.*電源.*組合|雙零件套餐/i.test(core)) return rule('bundle');
  if (SERVER_OR_ADAPTER.test(text)) return rule('accessory');
  if (found.length && LAPTOP.test(core) && !LAPTOP_PART.test(core) && !/(?:適用|支援|相容)[^，,]{0,8}(?:筆電|筆記型)/.test(core)) return rule('whole_laptop');
  // A spec list (memory, storage, OS, 'xx主機') is a complete computer even when the CPU is only 'i5處理器'.
  if (isWholeSystem(core, found) || WHOLE_WORDS.test(core) || PC_LINES.test(core)
    || (found.some(m => m.category === 'part_cpu') && /(?:RTX|GTX|RX)?\s*\d{4}\s*(?:Ti)?\s*顯(?:示)?卡/i.test(core) && !/^[^,，]*顯(?:示)?卡\s*$/.test(core))) return rule(isLaptop(core) ? 'whole_laptop' : 'whole_desktop');
  // 'B760M 主板 支持 i5 13400F': a board listing that names compatible CPUs.
  if (BOARD_WORDS.test(core) && /支持|支援|之池|兼容|相容|適用/.test(core) && !BUNDLE_LINK.test(core)) return rule('part_motherboard');
  if ((/組合包|超值組|優惠組|顯(?:示)?卡組合|(?:顯示卡|顯卡)\s*[+＋]|(?:配|搭|加)\S{0,8}(?:電源|機殼|主機板|SSD|記憶體|螢幕)/.test(core) || CPU_COMBO.test(core)
    || PSU_ALONG.test(core) || MULTI_UNIT.test(core)) && found.length) return rule('bundle');
  // 'H610M 主機板 + i5-12400' and 'RTX3060 顯示卡 + 2TB SSD' are part bundles, not the part itself.
  const cpuMention = found.some(m => m.category === 'part_cpu') || /CPU|處理器|\bi[3579]\b|Ryzen/i.test(core);
  if ((cpuMention && (CHIPSET.test(core) || BOARD_WORDS.test(core)) && BUNDLE_LINK.test(core)) || GPU_COMBO.test(core)) return rule('bundle');
  // 'Ultra 7 265K華碩z890主板吹雪': a CPU with a brand's board, no '+' between them. '適用 Z890 主板' and
  // '主板B660/B760 推薦款' only name boards that fit.
  if (found.some(m => m.category === 'part_cpu') && BOARD_WORDS.test(core) && !/支持|支援|之池|兼容|相容|適用/.test(core)
    && /(?:華碩|微星|技嘉|華擎|七彩虹|銘瑄|ROG|asus|msi|gigabyte|asrock)[^，,/]{0,16}[HBZXA]\d{2,3}/i.test(core)) return rule('bundle');
  // A title that names its own part type ('xx 顯示卡', 'xx CPU 處理器') is that part; the trained model can mislabel these.
  const own = found.length && new Set(found.map(m => m.category)).size === 1 ? found[0].category : null;
  if (own === 'part_gpu' && /顯(?:示)?卡|繪圖卡|獨顯|graphics|video\s*card/i.test(text)) return rule('part_gpu');
  if (own === 'part_cpu' && /處理器|CPU|散片|盒裝|tray|MPK/i.test(text)) return rule('part_cpu');
  if (/工業機殼|伺服器機殼|主機機箱/i.test(text)) return rule('part_case');
  if (/電競桌機|(?<!適用(?:於)?)桌上型電腦(?![電腦\s]*(?:處理器|CPU|顯卡|顯示卡|遊戲處理器|電競3D|用))|(?:文書|商用|套裝|電競|電腦)主機|套裝機/i.test(text)) return rule('whole_desktop');
  if (found.some(m => m.category === 'part_cpu') && found.some(m => m.category === 'part_gpu')) return rule(isLaptop(text) ? 'whole_laptop' : 'whole_desktop');
  if (found.some(m => m.category === 'part_cpu' && /^(?:u|h|hx)$/.test(m.suffix)) && /\d+\s*G(?:B)?\s*\/\s*\d+\s*(?:G|T)/i.test(text)) return rule('whole_laptop');
  if (/^(?:二手|中古|全新)?\s*(?:電腦)?機殼/i.test(text)) return rule('part_case');
  if (/^(?:桌機|筆電|Laptop)?\s*DDR[345]\s+\d+GB$/i.test(text.trim())) return rule('part_ram');
  // Older GeForce cards often list only their vendor SKU, not RTX/GTX or the word 'graphics'.
  if (/(?:\bGT\s*\d{3,4}\b|\bN\d{3}K?-\dG)/i.test(text) && /DDR|MHz|HDMI|DVI|VGA/i.test(text)) return rule('part_gpu');
  // Known component labels prevent 'laptop RAM' from becoming a whole laptop.
  if (prediction && prediction.score >= 0.6 && /^(?:part_|accessory)/.test(prediction.label)) return { ...prediction, source: 'model' };
  if (DESKTOP.test(text)) return rule('whole_desktop');
  if (LAPTOP.test(text)) return rule('whole_laptop');
  if (prediction && prediction.score >= 0.5) return { ...prediction, source: 'model' };
  // A model-only listing still has useful type evidence; accessories already handled above.
  if (found.length && new Set(found.map(m => m.category)).size === 1) return rule(found[0].category);
  if (/DDR[345]|記憶體/i.test(text)) return rule('part_ram');
  if (/主機板/i.test(text)) return rule('part_motherboard');
  if (/SSD|固態/i.test(text)) return rule('part_ssd');
  if (/電源供應器|\bPSU\b/i.test(text)) return rule('part_psu');
  if (/機殼/.test(text)) return rule('part_case');
  if (HARDWARE.test(text)) return { label: 'accessory', score: 0, source: 'fallback' };
  return { label: 'not_pc', score: 0, source: 'fallback' };
}

function isComputerListing(name, productType, cpu = extractCPU(name), gpu = extractGPU(name)) {
  const result = classifyComputerProduct(name);
  if (result.label === 'not_pc') return false;
  if (productType === 'laptop') return result.label === 'whole_laptop';
  return result.label === 'whole_desktop' || (result.source === 'fallback' && cpu !== 'UNKNOWN' && gpu !== 'UNKNOWN');
}

function isComputerProduct(item) {
  return classifyComputerProduct(item?.name || item?.title).label !== 'not_pc';
}

function matchesComputerSearch(item, keyword, { precise = false, predict = classifyProduct } = {}) {
  const name = productTitle(item?.name || item?.title);
  const target = policy.intent(keyword);
  if (target.kind === 'part') return matchesPartSearch(name, target, precise);
  const result = classifyComputerProduct(name, predict);
  if (result.label === 'not_pc' || (precise && (DEFECTIVE.test(name) || NEGOTIABLE.test(name)))) return false;
  if (target.kind === 'computer') {
    const type = target.category === 'whole_pc' ? /^whole_/.test(result.label) : result.label === target.category;
    if (!type || result.source === 'fallback' || (precise && notOneComputer(name))) return false;
    const rest = String(keyword).normalize('NFKC').replace(target.raw, '').replace(target.word, '');
    const extra = policy.compact(rest).replace(/intel|core|amd|ryzen|nvidia|geforce|radeon|英特爾|超微|輝達/g, '');
    const title = name.replace(/\{[^}]*\}/g, ' ');
    return (!extra || policy.compact(name).includes(extra))
      && (target.target.kind === 'series' ? policy.matchesSeries(title, target.target, precise) : policy.matchesModel(title, target.target, precise));
  }
  if (target.category === 'part_gpu' && GPU_FAN_ACCESSORY.test(name)) return false;
  if (target.kind === 'model') {
    const canonical = value => policy.compact(value).replace(/華碩/g, 'asus').replace(/微星/g, 'msi').replace(/技嘉/g, 'gigabyte')
      .replace(/英特爾|intelcore/g, 'intel').replace(/geforce|顯示卡|顯卡|處理器|cpu|gpu/g, '').replace(/gb/g, 'g');
    // Brand words are implied by the model, so 'intel i5-12400' finds the same listings as 'i5-12400'.
    const extra = target.raw ? canonical(String(keyword).replace(target.raw, ''))
      .replace(/intel|core|amd|ryzen|nvidia|radeon|輝達|超微/g, '') : '';
    return (!extra || canonical(name).includes(extra)) && policy.matchesModel(name, target, precise)
      && (!precise || (result.label === target.category && result.source !== 'fallback'));
  }
  // '電腦' alone keeps every computer product in a normal search.
  if (target.kind === 'category' && (target.category !== 'whole_pc' || precise)) {
    if (/^whole_/.test(target.category)) {
      const type = target.category === 'whole_pc' ? /^whole_/.test(result.label) : result.label === target.category;
      return type && result.source !== 'fallback' && (!precise || (!notOneComputer(name) && namesComputer(name)));
    }
    if (precise) return result.label === target.category && result.source !== 'fallback';
    return result.label === target.category || policy.compact(name).includes(policy.compact(keyword));
  }
  if (/^(?:電腦|電腦產品|電腦零件|硬體)$/i.test(policy.compact(keyword))) return true;
  return policy.compact(name).includes(policy.compact(keyword));
}

module.exports = { productTitle, isUnrelatedProduct, classifyComputerProduct, isComputerListing, isComputerProduct, matchesComputerSearch, rutenCondition };
