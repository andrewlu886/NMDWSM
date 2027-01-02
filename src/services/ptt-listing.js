// 把一篇 PTT HardwareSale 文章拆成一件一件的商品，各自判斷價格與是否已售出。
// 判斷不出來的一律不回傳，不猜測，也不把合售總價拆給單一商品。
const cheerio = require('cheerio');
const policy = require('../../public/market-search-policy');

const nfkc = value => String(value || '').normalize('NFKC').replace(/\r/g, '');
const plain = value => nfkc(value).replace(/\s+/g, ' ').trim();
const SALE_TITLE = /^\s*[[【]\s*(?:賣|售)\s*[/\]】]/;
// 「升級故售出」「售出後不退」「若已售出會編輯」說的是出售原因或規則，不是已售出。
const NOT_SOLD = /(?:尚|還|仍)?(?:未|沒|無)(?:有)?(?:售出|賣出|成交|售)|(?:若|如|如果|一旦)已?(?:經)?[售賣]出|已[售賣]出(?:前|後|則|時|者)|(?<!已|已經)[售賣]出(?:前|後|會|即|將|則|時|者|恕|概|不退)|(?<=故|所以|因此|想|欲|低|升級|換下|換機|換卡|汰換|便宜|誠心|割愛|忍痛)[售賣]出/g;
const SOLD_WORDS = '已售出|已售|已賣出|已賣|已成交|已預[訂定]|已保留|已收訂|已下架|暫售|暫[訂定]|交易中|售罄|售畢|售完|完售|停售|停賣|撤售|不賣了|沒了|已無|[售賣](?:出|掉|完)了|賣掉|(?:皆|都|均)[售賣]出|[售賣]出(?=[售賣]出|\\s*剩)|已出(?:售|貨|清)?(?=$|[\\s)\\]】,。!])|\\bsold(?:\\s*out)?\\b|\\breserved\\b|\\bpending\\b';
const MARK = new RegExp(`${SOLD_WORDS}|[([【<*{]\\s*(?:全(?:部|數)?)?(?:售出|賣出|成交|預[訂定]|保留|售(?=\\s*[)\\]】>*}]))|全(?:部|數)(?:售出|賣出|成交)|(?:^|[\\s\\d元])(?:售出|賣出|預[訂定]|保留)\\s*(?:$|[\\s。!,.:])`, 'im');
const ALL_SOLD = /全(?:部|數)?(?:已)?(?:售出|售|賣出|成交)|(?:都|皆)已?(?:售出|賣出|售)|售罄|完售|\ball\s*sold\b/i;
const REPLY_SOLD = /已?售出|已售|售畢|售完|售罄|賣出|賣掉|成交|預[訂定]|保留|收訂|\bsold\b/i;
const NO_HAGGLE = /(?:恕|謝絕|婉拒|均|皆)?不(?:接受|再)?(?:議價|二價|殺價|講價|小議)|謝絕議價|議價(?:不回|勿擾|免問)/g;
const VARIABLE = /議價|面議|可優惠|小議|價格另議|價格浮動|私訊報價|私訊詢價|起標|競標|出價|依規格|選規格|多款價格|價格區間|(?:\d|元)\s*起/;
const PAID = '(?:原價屋|原價|原|原售|原購入價?|購入價?|買價|市價|新品價?|官網|定價|原本)';
const TIE = /不拆|不分售|不單賣|綁售|合售/;

const isSold = text => MARK.test(nfkc(text).replace(NOT_SOLD, ' '));

// 賣家逐項編號時才依編號拆開；編號必須由 1（或 A）開始連續，避免把「2.600」誤認成第 2 項。
// skip 是只有合售價、沒有單買價的編號，允許跳過。
function blocks(text, skip = new Set()) {
  const lines = nfkc(text).split('\n').map(line => line.trim()).filter(Boolean);
  for (const pattern of [/^[([【]?(\d{1,2}|[A-Ha-h])[)\].、:=】]\s*(.*)$/, /^(\d{1,2})\s+(.*)$/]) {
    const out = [], before = [];
    for (const line of lines) {
      const m = line.match(pattern);
      const order = m && (/\d/.test(m[1]) ? Number(m[1]) : m[1].toUpperCase().charCodeAt(0) - 64);
      let next = (out.at(-1)?.key || 0) + 1;
      while (next < order && skip.has(next)) next++;
      if (m && order === next) out.push({ key: order, text: m[2] });
      else if (out.length) out[out.length - 1].text += '\n' + line;
      else before.push(line);
    }
    if (out.length > 1 || (out.length && !before.length)) return { numbered: true, items: out, before: before.join('\n') };
  }
  return { numbered: false, items: lines.length ? [{ key: null, text: lines.join('\n') }] : [], before: '' };
}

function amount(value) {
  let text = plain(value).replace(NO_HAGGLE, ' ');
  // 正常價格不會寫到 300 字；過長的內容不判讀，也避免拖慢查詢。
  if (!text || text.length > 300 || VARIABLE.test(text)) return null;
  text = text
    .replace(/\+?\s*1\s*[yY]\s*(?:\+\s*退文?)?|\+\s*退文?/g, ' ')
    .replace(/\([^()]*\)/g, part => /\d{3,}/.test(part) && !/運|寄|店到店|賣貨便|面交|自取|7-?11|全家|原價|購入|扣|減|省/.test(part) ? part : ' ')
    .replace(/7\s*-?\s*(?:11|eleven)/gi, ' ')
    .replace(new RegExp(`${PAID}\\s*[:約]?\\s*(?:NT)?\\$?\\s*[\\d,]+\\s*元?`, 'g'), ' ')
    .replace(/(?:(?:面交|自取)[、/或]?)+\s*(?:再|可|皆)?\s*[-減扣折]\s*\$?\s*\d+\s*元?/g, ' ')
    .replace(/(?:運費|郵資|手續費|運)\s*[:+]?\s*\$?\s*\d{1,3}(?![\d,])\s*元?/g, ' ')
    .replace(/[+加]\s*(?:賣貨便|店到店|郵寄|寄送|運費)?\s*\$?\s*\d{1,3}(?![\d,])\s*元?/g, ' ')
    .replace(/(\d[\d,]*)\s*元?\s*(?:-+>|=+>|→|降至|降為|改為|改)\s*(?:NT)?\$?\s*(\d[\d,]*)/g, '$2')
    .replace(/(\d)[^\d=]*=\s*\$?\s*[\d,]+\s*元?\s*$/, '$1')
    .replace(/\b(?!NTD?\d|TWD\d)[A-Z]{1,6}-?\d{2,5}[A-Z0-9]*\b|\b\d{3,5}(?!NTD?\b|TWD\b)[A-Z][A-Z0-9]*\b/gi, ' ');
  const numbers = [...text.matchAll(/(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?/g)].map(m => Number(m[0].replace(/,/g, '')));
  // 20 元以下多半是數量、項次或「1=12500」這類寫法沒拆乾淨，不當成價格。
  if (numbers.some(n => !Number.isSafeInteger(n) || n < 20)) return null;
  if (numbers.length === 1) return numbers[0];
  // 「面交 4300、寄送 4360」是同一件的兩種取貨方式；差距不像運費時不猜。
  if (numbers.length === 2 && /面交|自取/.test(text) && /運|寄|店到店|賣貨便|超商|宅配/.test(text) && Math.abs(numbers[0] - numbers[1]) <= 300) return Math.min(...numbers);
  return null;
}

// 「1+2 打包 5000」是選購組合，不影響單買價；寫明不拆賣的編號則不能單買。
function priceLines(text) {
  const tied = new Set(), combined = new Set(), kept = [];
  for (const line of nfkc(text).split('\n')) {
    const combo = line.match(/^\s*[([]?(\d{1,2}(?:\s*[+&、,~-]\s*\d{1,2})+)[)\]]?(?![\d,]*\d)\s*(?=[.:=\s\u4e00-\u9fff$])/);
    if (combo) {
      for (const key of combo[1].match(/\d+/g).map(Number)) { combined.add(key); if (TIE.test(line)) tied.add(key); }
      continue;
    }
    if (/^\s*(?:一起|全部|全收|合購|打包|整組|總共|以上)/.test(line)) { if (TIE.test(line)) return null; continue; }
    kept.push(line);
  }
  return { tied, combined, text: kept.join('\n') };
}

// 同一項寫了好幾行零件時全部列出，讓人看得出這個價格包含哪些東西。
function wholeName(text) {
  const lines = nfkc(text).split('\n').map(plain).filter(line => line && !/^(?:https?:|\()/.test(line) && /[A-Za-z0-9\u4e00-\u9fff]/.test(line));
  return lines.join(' / ').slice(0, 160);
}

function read(html, listTitle) {
  const $ = cheerio.load(html), content = $('#main-content').clone();
  if (!content.length) throw new Error('文章內容無法讀取');
  const meta = tag => $('.article-metaline').filter((_, node) => $(node).find('.article-meta-tag').text() === tag).find('.article-meta-value').text();
  const title = meta('標題') || listTitle, seller = meta('作者').trim().split(/\s+/)[0];
  const replies = seller ? content.find('.push').toArray().filter(node => $(node).find('.push-userid').text().trim() === seller)
    .map(node => plain($(node).find('.push-content').text()).replace(/^:\s*/, '')) : [];
  content.find('.push, .article-metaline, .article-metaline-right, .f2').remove();
  // 板規範本提到的售出、全新與罰則不是賣家的內容。
  const body = nfkc(content.text()).split(/\n--\s*\n/)[0].replace(/\((?:禁止販售未拆封|沒有明確價格|購買日期、保固有無|購買憑證)[^\n)]*\)?/g, '');
  const section = label => body.match(new RegExp(`(?:${label})[ \\t]*:[ \\t]*([\\s\\S]*?)(?=\\n[ \\t]*[◎○●]|$)`))?.[1].trim() || '';
  return { title: nfkc(title), replies, body, model: section('硬體型號|商品名稱|產品名稱|物品名稱'), price: section('欲售價格|售價|價格'),
    condition: section('品樣狀況|商品狀況|使用狀況') };
}

// 只清掉「附件全新」「全新購入」「售出原因」這類不是在講商品現況的字，供後續的二手與已售檢查使用。
function evidence(text) {
  return plain(text).replace(NOT_SOLD, ' ').replace(NO_HAGGLE, ' ')
    .replace(/(?:原廠|盒裝|附)?(?:風扇|塔扇|散熱器|散熱膏|散熱片|擋板|背板|螺絲|配件|線材|支架|外盒|包裝)[^,。;\n]{0,4}(?:全新)?(?:未使用|未拆封|全新)|(?:含|附|送|贈)[^,。;\s]{0,4}全新[^,。;\s]{0,6}|(?:全新|未使用)(?:過)?(?:的)?(?:原廠)?(?:全新)?(?:風扇|塔扇|散熱器|配件|擋板)/g, ' ')
    .replace(/全新(?=購入|購買|入手|買入)|(?:幾乎|近乎|幾近|接近|近)(?:未使用|全新)/g, ' ');
}

function parsePttItems(html, listTitle) {
  const post = read(html, listTitle);
  if (!SALE_TITLE.test(nfkc(listTitle)) || !SALE_TITLE.test(post.title) || !post.price) return [];
  const names = blocks(post.model), priced = priceLines(post.price);
  if (!priced) return [];
  const prices = blocks(priced.text, priced.combined), conditions = blocks(post.condition);
  const title = plain(post.title).replace(/^[[【][^\]】]*[\]】]\s*/, '');
  const rest = post.body.replace(post.model, '\n').replace(post.price, '\n').replace(post.condition, '\n');
  const many = names.items.length > 1 || prices.items.length > 1;
  const replies = post.replies.filter(text => REPLY_SOLD.test(text.replace(NOT_SOLD, ' ')));
  if (ALL_SOLD.test(nfkc([post.title, rest].join('\n')).replace(NOT_SOLD, ' '))) return [];

  if (!many) {
    if (isSold(post.title) || isSold(post.body) || replies.length) return [];
    const price = amount(prices.items[0]?.text);
    // 標題只寫「5060 Ti 16G」時，改用內文寫明系列的型號，才對得上搜尋。內文列出多個零件時是整組，保留標題，
    // 否則整組價格會被看成其中一個零件的價格。
    const parts = wholeName(names.items[0]?.text), model = parts.includes(' / ') ? '' : parts;
    const bare = !policy.models(title).length && policy.models(model).some(m => new RegExp(`(?<!\\d)${modelDigits(m)}(?!\\d)`).test(title));
    const name = bare ? model : title;
    return price ? [{ name, price, evidence: `${name} ${evidence(post.condition)}`, specificationText: `${post.model} ${post.condition}` }] : [];
  }
  let list = names.items;
  if (!names.numbered) {
    // 沒編號時，只有型號行數和價格行數相同才逐行對應。
    const lines = nfkc(post.model).split('\n').map(line => line.trim()).filter(Boolean);
    const costs = prices.numbered ? prices.items : [];
    if (lines.length !== costs.length) return [];
    list = lines.map((text, index) => ({ key: index + 1, text }));
  }
  if (!prices.numbered || isSold(rest) || isSold(conditions.numbered ? conditions.before : post.condition)) return [];
  // 價格編號比商品編號多，代表賣家漏寫編號，第 1 項可能混進其他商品，整篇不採用。
  if (prices.items.some(entry => !list.some(item => item.key === entry.key))) return [];
  // 列了好幾項卻只有一個價格，多半是整組價，不能算在第 1 項。
  if (prices.items.length === 1 && !priced.combined.size) return [];
  if (isSold(post.title) && !list.some(item => isSold(item.text)) && !prices.items.some(item => isSold(item.text))) return [];
  const gone = new Set();
  for (const text of replies) {
    const keys = (text.split(REPLY_SOLD)[0].match(/\d+/g) || []).map(Number), found = new Set();
    for (const key of keys) {
      const named = list.filter(item => new RegExp(`(?<!\\d)${key}(?!\\d)`).test(plain(item.text)));
      if (key <= list.length) found.add(key); else if (named.length === 1) found.add(named[0].key); else return [];
    }
    if (!found.size) return [];
    found.forEach(key => gone.add(key));
  }
  const out = [];
  for (const item of list) {
    const cost = prices.items.find(entry => entry.key === item.key), state = conditions.numbered
      ? `${conditions.before}\n${conditions.items.find(entry => entry.key === item.key)?.text || ''}` : post.condition;
    if (!cost || gone.has(item.key) || priced.tied.has(item.key) || [item.text, cost.text, conditions.numbered ? state : ''].some(isSold)) continue;
    const price = amount(cost.text), name = wholeName(item.text);
    if (price && name) out.push({ name, price, evidence: `${name} ${evidence(state)}`, specificationText: `${item.text} ${state || ''}` });
  }
  return out;
}

// PTT 搜尋只比對標題的連續文字，「i5-12400」找不到「i5 12400」或「12400」，所以改用型號數字查詢，再核對內文。
function pttSearchPlan(keyword) {
  const intent = policy.intent(keyword), target = intent.kind === 'computer' ? intent.target : intent;
  const number = target?.kind === 'model' ? modelDigits(target).match(/^\d{3,5}$/)?.[0] : null;
  if (!number) return { query: keyword, fits: null, exact: () => true };
  const mention = new RegExp(`(?<!\\d)${number}(?!\\d)`);
  return { query: number, fits: title => mention.test(nfkc(title)), exact: title => policy.matchesModel(nfkc(title), target, false) };
}
// ryzen55600 → 5600、i512400 → 12400、rtx4060 → 4060、ultra7265 → 265
function modelDigits(model) { return String(model.family).replace(/^(?:i|ryzen|ultra)[3579](?=\d)|^(?:rtx|gtx|rx)/, ''); }

// 標題整篇標示售出才略過；同時列出多件時可能只賣掉其中一件，要看內文。
function titleClosed(title) {
  // 保留「]」，開頭的「[賣/全國]賣出 某商品」是動詞，不是已售標記。
  const text = plain(title).replace(/^[[【][^\]】]*[\]】]\s*/, ']');
  return ALL_SOLD.test(text) || (isSold(text) && !/[/、,+&;]/.test(text) && policy.models(text).length < 2);
}

module.exports = { parsePttItems, pttSearchPlan, titleClosed, SALE_TITLE, amount, blocks };
