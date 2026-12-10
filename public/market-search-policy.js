(function (root, factory) {
  const api = factory();
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.MarketSearchPolicy = api;
})(typeof globalThis === 'object' ? globalThis : this, function () {
  function compact(value) { return String(value || '').normalize('NFKC').toLowerCase().replace(/[\s_-]+/g, ''); }

  function models(value) {
    // 'rtx5060tiRTX5070' names two cards.
    const text = String(value || '').normalize('NFKC').replace(/(ti|super|xtx|xt)(?=(?:rtx|gtx|rx)\s*\d)/gi, '$1 ');
    const result = [];
    for (const match of text.matchAll(/(RTX|GTX|RX)\s*-?\s*(\d{3,4})(?:\s*-?\s*(Ti\s*SUPER|TIS|SUPER|Ti|XTX|XT|GRE|LE|D\s*V2|D|S))?(?:(?![a-z0-9])|(?=\d{1,2}\s*G))/gi)) {
      const suffix = compact(match[3]).replace(/^s$/, 'super').replace(/^tis$/, 'tisuper');
      const family = compact(match[1] + match[2]);
      result.push({ category: 'part_gpu', family, suffix, raw: match[0], model: family + suffix });
    }
    // A brand glued to the model ('Inteli5', or 'intel i5' once a search strips spaces) still names the model.
    for (const match of text.matchAll(/(?:\b|(?<=intel|core|酷睿))i([3579])\s*-?\s*(\d{4,5})(KF|KS|HX|F|K|T|U|H|P|G[1-7])?(?![a-z0-9])/gi)) {
      result.push({ category: 'part_cpu', family: `i${match[1]}${match[2]}`, suffix: compact(match[3]), raw: match[0], model: compact(match[0]) });
    }
    // Laptop chips too: 'R7 7840HS', 'Ryzen 5 7535U', 'R9 8945HX'.
    for (const match of text.matchAll(/(?:Ryzen\s*|\bR|(?<=amd)R)([3579])\s*-?\s*(\d{4})(HX3D|HX|HS|H|U|GE|GT|X3D|XT|X|G|F)?(?![a-z0-9])/gi)) {
      const family = `ryzen${match[1]}${match[2]}`, suffix = compact(match[3]);
      result.push({ category: 'part_cpu', family, suffix, raw: match[0], model: family + suffix });
    }
    // Core Ultra: 'Core Ultra 7 265K', 'Ultra7 265KF', 'U7-265K', 'CU5-225F', and the laptop chips in whole computers
    // ('U7-155H', 'Ultra 7 255HX', 'Ultra 7 258V'). 'Plus' ('270K Plus', '270KP') only comes on its own numbers
    // (250, 270, 290), so a listing that leaves it out names the same chip.
    for (const match of text.matchAll(/(?:(?:Core\s*)?Ultra\s*|(?:\b|(?<=cpu|intel))C?U)([3579])\s*-?\s*([1-3]\d{2})(KF|K|F|HX|H|V|U|T)?(\s*Plus|(?<=K|KF|HX)P)?(?![a-z0-9])/gi)) {
      const family = `ultra${match[1]}${match[2]}`, suffix = compact(match[3]);
      result.push({ category: 'part_cpu', family, suffix, raw: match[0], model: family + suffix });
    }
    return result;
  }

  // CPU series a listing names, with or without a model number: 'i7' (Core i7), 'u7' (Core Ultra 7, 'Ultra X7',
  // 'U7-155H', 'CU7'), 'r7' (Ryzen 7, 'R7-7735HS', Acer's 'R5-330') and 'a7' (Ryzen AI 7). 'R7 250 2G' and
  // 'R5獨顯' are Radeon cards, 'S10Ultra5G' a tablet.
  function series(value) {
    const text = String(value || '').normalize('NFKC');
    const found = new Set();
    for (const m of models(text)) {
      const tier = m.family.match(/^(i|ryzen|ultra)([3579])\d/);
      if (tier) found.add({ i: 'i', ryzen: 'r', ultra: 'u' }[tier[1]] + tier[2]);
    }
    for (const m of text.matchAll(/(?:\b|(?<=intel|core|酷睿|英特爾|tm|®))i([3579])(?![a-z0-9])/gi)) found.add('i' + m[1]);
    for (const m of text.matchAll(/(?:Core\s*)?Ultra\s*X?([3579])(?![0-9]|G(?![a-z]))|(?:\b|(?<=cpu|intel))C?U([3579])(?![a-z0-9])/gi)) found.add('u' + (m[1] || m[2]));
    for (const m of text.matchAll(/Ryzen\s*(?:TM|®)?\s*(AI\s*)?([3579])(?![0-9])|(?<!Radeon\s*)(?:\b|(?<=amd|tm|®))R([3579])(?![a-z0-9])(?!\s*(?:-?\s*\d{3}X?\s*\d{1,2}\s*G|獨顯|顯卡|顯示卡))/gi)) {
      found.add((m[1] ? 'a' : 'r') + (m[2] || m[3]));
    }
    return found;
  }

  // A series before a computer word ('i7桌電', 'R5筆電', 'u7筆電', 'Ryzen AI 9筆電'). Core i searches take the
  // matching Core Ultra tier too, Ryzen searches the matching Ryzen AI tier; Core Ultra and Ryzen AI searches
  // take only their own series.
  function seriesTarget(prefix) {
    const m = compact(prefix).match(/(ryzenai|coreultra|ultra|ryzen|cu|i|r|u)([3579])$/);
    if (!m) return null;
    const family = { ryzenai: 'a', coreultra: 'u', ultra: 'u', cu: 'u', ryzen: 'r' }[m[1]] || m[1];
    const accepts = family === 'i' ? ['i', 'u'] : family === 'r' ? ['r', 'a'] : [family];
    return { kind: 'series', family, tier: m[2], accepts: accepts.map(f => f + m[2]) };
  }

  const aliases = [
    ['part_cpu', /^(?:cpu|處理器|中央處理器)$/i],
    ['part_gpu', /^(?:gpu|顯卡|顯示卡|繪圖卡)$/i],
    ['part_ram', /^(?:ram|記憶體|ddr[345])$/i],
    ['part_ssd', /^(?:ssd|固態硬碟)$/i],
    ['part_hdd', /^(?:hdd|傳統硬碟|機械硬碟)$/i],
    ['part_motherboard', /^(?:主機板|motherboard)$/i],
    ['part_case', /^(?:機殼|電腦機殼)$/i],
    ['part_psu', /^(?:psu|電源供應器)$/i],
    ['part_cooling', /^(?:cpu散熱器|散熱器|水冷|散熱風扇)$/i],
    ['whole_desktop', /^(?:主機|桌機|桌電|桌上型電腦|桌上型主機|電腦主機|套裝機|套裝主機|套裝電腦|(?:電競|文書|商用|遊戲)(?:主機|桌機|桌電)|desktop(?:pc)?|pc)$/i],
    ['whole_laptop', /^(?:電競|文書|商務|商用|遊戲|輕薄)?(?:筆電|筆記型電腦|筆記本)$|^(?:laptop|notebook)$/i],
    // '電腦' alone keeps every computer product in a normal search; precise search takes desktops and laptops.
    ['whole_pc', /^(?:電競|文書|商用|遊戲)?電腦$/],
    ['part_monitor', /^(?:螢幕|顯示器|monitor)$/i],
    ['accessory_keyboard', /^(?:鍵盤|keyboard)$/i],
    ['accessory_mouse', /^(?:滑鼠|mouse)$/i],
    ['accessory_controller', /^(?:手把|搖桿|遊戲手把|controller|gamepad)$/i]
  ];

  // Computer searches: a CPU or GPU model followed by a computer word. '電腦'/'PC' takes desktops and
  // laptops, '主機'/'桌機'/'桌上型電腦' desktops only, '筆電'/'筆記型電腦' laptops only.
  const COMPUTER_WORD = /\s*(?:電競|文書|遊戲|商用)?\s*(?:(桌上型電腦|桌上型主機|桌機|桌電|電腦主機|套裝主機|套裝機|主機|desktop(?:\s*pc)?)|(筆記型電腦|筆記本|筆電|laptop|notebook)|(電腦|pc))$/i;

  // Part searches by spec ('750W 電源供應器', 'DDR5 32G', 'B760M', '990 PRO 2TB', 'IronWolf 4TB'). Part words,
  // specs and brands are taken out of the keyword; what is left (product lines such as 'FOCUS GX-750') must
  // appear in the listing. Brands only count when nothing else names the product. Searches arrive without
  // spaces ('SN850X1TB', '1TBSSD', 'DDR5600032G'), so known lines and glued specs are taken out first.
  const PART_WORDS = [
    ['part_psu', /電源供應器|電供|電源|PSU|power\s*supply/i],
    ['part_ram', /記憶體|內存|\bRAM\b/i],
    ['part_motherboard', /主機板|主機版|主板|motherboard/i],
    ['part_ssd', /固態硬碟|固態|SSD/i],
    ['part_hdd', /傳統硬碟|機械硬碟|HDD/i],
    ['storage', /硬碟/i]
  ];
  const CHIPSET = /(?<![0-9])((?:H(?:110|170|270|310|370|410|470|510|610|670|770|810)|B(?:150|250|350|360|365|450|460|550|560|650|660|760|840|850|860)|Z(?:170|270|370|390|490|590|690|790|890)|X(?:370|470|570|670|870)|A(?:320|520|620)))([A-Z])?(?![0-9])/gi;
  // Lines whose names end in digits or letters that would run into a glued size ('NV31TB', '990PRO2TB').
  const LINE_NAMES = /9[789]0\s*(?:pro|evo)|870\s*(?:evo|qvo)|sn\d{3,4}x?|nv[123]|kc3000|ironwolf(?:\s*pro)?|skyhawk|barracuda|firecuda|exos|rm\d{3,4}[ex]?|focus\s*gx-?\d{3,4}|vertex|mwe(?:\s*gold)?/gi;
  const PART_LINES = [
    ['part_hdd', /ironwolf|skyhawk|exos|那嘶狼|酷狼|紫標|紅標/i],
    ['storage', /barracuda|firecuda|新梭魚|藍標|黑標|wd\s*_?\s*(?:blue|black)/i],
    ['part_ssd', /^9[789]0|^870|^sn\d|^nv[123]$|kc3000|\bt[57]00\b|\bp[35]\s*plus|\bmp[67]00/i],
    ['part_psu', /^rm\d|focus|vertex|\bgx-?\d{3,4}\b|^mwe/i]
  ];
  const PART_BRANDS = /海韻|seasonic|海盜船|corsair|全漢|\bfsp\b|振華|super\s*flower|酷碼|cooler\s*master|安耐美|enermax|銀欣|silverstone|曜越|thermaltake|be\s*quiet|威騰|western\s*digital|西部數據|西部資料|西數|\bwd\b|三星|samsung|希捷|seagate|金士頓|kingston|美光|crucial|威剛|adata|芝奇|g\.?skill|十銓|team\s*group|創見|transcend|東芝|toshiba|鎧俠|kioxia|華碩|\basus\b|微星|\bmsi\b|技嘉|gigabyte|華擎|asrock/gi;
  // Brands of parts, each with its spellings (garbled cross-border ones too: '金溼頓' is Kingston).
  const BRAND_NAMES = [
    ['kingston', /金士頓|金溼頓|金頓|kingston/i], ['samsung', /三星|叄興|samsung/i], ['wd', /western\s*digital|西部數據|西部資料|西數|威騰|\bwd(?:_|\b)/i],
    ['seagate', /希捷|seagate/i], ['corsair', /海盜船|corsair/i], ['seasonic', /海韻|seasonic/i], ['crucial', /美光|鎂光|crucial|micron/i],
    ['biwin', /佰維|biwin/i], ['lexar', /雷克沙|lexar/i], ['zhitai', /致態|致鈦|zhitai/i], ['adata', /威剛|adata|\bxpg\b/i],
    ['teamgroup', /十銓|team\s*group|t-force/i], ['transcend', /創見|transcend/i], ['toshiba', /東芝|toshiba/i], ['kioxia', /鎧俠|kioxia/i],
    ['hynix', /海力士|hynix/i], ['kimtigo', /金泰克|kimtigo/i], ['apacer', /宇瞻|apacer/i], ['gskill', /芝奇|g\.?skill/i],
    ['fsp', /全漢|\bfsp\b/i], ['superflower', /振華|super\s*flower/i], ['coolermaster', /酷碼|cooler\s*master/i], ['montech', /君主|montech/i],
    ['deepcool', /九州風神|deepcool/i], ['antec', /安鈦克|antec/i], ['thermaltake', /曜越|thermaltake/i], ['silverstone', /銀欣|silverstone/i]
  ];
  // Product lines that only one brand makes.
  const LINE_BRANDS = [
    ['kingston', /^(?:nv[123]|kc3000|a400|fury)/], ['samsung', /^(?:9[789]0(?:pro|evo)|870(?:evo|qvo))/], ['wd', /^(?:sn\d{3,4}|藍標|黑標|紅標|紫標)/],
    ['seagate', /^(?:ironwolf|skyhawk|barracuda|exos|firecuda)/], ['corsair', /^(?:rm|hx|sf)\d{3,4}/], ['seasonic', /^(?:focus|vertex)/],
    ['crucial', /^(?:t[57]00|p[35]plus)/], ['coolermaster', /^mwe/]
  ];
  // Brands named as compatibility ('適用 華碩筆電') are not the maker.
  function partBrands(value) {
    const text = String(value || '').normalize('NFKC').replace(/(?:適用|支援|支持|相容|兼容|for)\s*\S{0,6}/gi, ' ');
    return new Set(BRAND_NAMES.filter(([, pattern]) => pattern.test(text)).map(([name]) => name));
  }

  // One spelling per brand and line, so '西部數據', '威騰' and 'WD' all read 'wd'.
  function partText(value) {
    return compact(String(value || '').normalize('NFKC')
      .replace(/western\s*digital|西部數據|西部資料|西數|威騰|wd_/gi, 'wd').replace(/seasonic/gi, '海韻').replace(/samsung/gi, '三星')
      .replace(/seagate/gi, '希捷').replace(/酷狼|那嘶狼/g, 'ironwolf').replace(/新梭魚/g, 'barracuda').replace(/\bblue\b/gi, '藍標').replace(/\bblack\b/gi, '黑標'));
  }

  function partIntent(keyword) {
    let text = String(keyword || '').normalize('NFKC')
      .replace(/DDR([345])\s*-?\s*(\d{4})(\d{1,3})\s*G/gi, 'DDR$1 $2 $3G').replace(/DDR([345])(\d{1,3})\s*G/gi, 'DDR$1 $2G');
    let category = null, m;
    const spec = {};
    const lines = [];
    text = text.replace(LINE_NAMES, name => { lines.push(name); return '|'; });
    for (const [name, pattern] of PART_WORDS) {
      if (!pattern.test(text)) continue;
      category = category || name;
      text = text.replace(new RegExp(pattern.source, 'gi'), '|');
    }
    if ((m = text.match(/DDR\s*-?\s*([345])/i))) { spec.ddr = m[1]; category = category || 'part_ram'; text = text.replace(m[0], '|'); }
    if ((m = text.match(/(?<![\d.])(\d{3,4})\s*W(?![a-z])/i))) { spec.watt = Number(m[1]); category = category || 'part_psu'; text = text.replace(m[0], '|'); }
    const chips = [...text.matchAll(CHIPSET)];
    if (chips.length === 1) { spec.chipset = (chips[0][1] + (chips[0][2] || '')).toUpperCase(); category = category || 'part_motherboard'; text = text.replace(chips[0][0], '|'); }
    if ((m = text.match(/(?<![\d.])(\d+(?:\.\d+)?)\s*(TB?|GB?)(?![a-z])/i))) {
      const gb = Number(m[1]) * (/^t/i.test(m[2]) ? 1000 : 1);
      if (category === 'part_ram') spec.ramGb = gb; else spec.storageGb = gb;
      text = text.replace(m[0], '|');
    }
    if (category === 'part_ram' && (m = text.match(/(?<!\d)([1-9]\d{3})(?:\s*MHz)?(?!\d)/i))) { spec.speed = m[1]; text = text.replace(m[0], '|'); }
    const brands = (text.match(PART_BRANDS) || []).map(partText);
    const phrases = [...lines, ...text.replace(PART_BRANDS, '|').split('|')].map(partText).filter(Boolean);
    category = category || PART_LINES.find(([, pattern]) => phrases.some(phrase => pattern.test(phrase)))?.[0] || null;
    if (!category) return null;
    if (!phrases.length && !brands.length && !Object.keys(spec).length) return null;
    // The maker the keyword means: named outright, or implied by the line ('NV3' is Kingston).
    const makers = [...partBrands(keyword), ...phrases.flatMap(phrase => LINE_BRANDS.filter(([, pattern]) => pattern.test(phrase)).map(([name]) => name))];
    return { kind: 'part', category, spec, phrases, brands, makers: [...new Set(makers)] };
  }

  // The model number and any suffix as written in the keyword.
  function shortRaw(keyword, digits) {
    return (String(keyword).normalize('NFKC').match(new RegExp(digits + '[A-Za-z0-9]*(?:\\s*(?:Ti|SUPER|XTX|XT|GRE)\\b)?', 'i')) || [digits])[0];
  }

  function intent(keyword) {
    const query = compact(keyword);
    const text = String(keyword || '').normalize('NFKC').trim();
    const pc = text.match(COMPUTER_WORD);
    if (pc && pc.index > 0) {
      const prefix = text.slice(0, pc.index);
      const category = pc[1] ? 'whole_desktop' : pc[2] ? 'whole_laptop' : 'whole_pc';
      const target = intent(prefix);
      if (target.kind === 'model') return { kind: 'computer', category, target, raw: target.raw, word: pc[0].trim() };
      const line = seriesTarget(prefix);
      if (line) {
        const raw = prefix.match(/(?:ryzen\s*ai|core\s*ultra|ultra|ryzen|cu|i|r|u)\s*-?\s*[3579]\s*$/i)[0].trim();
        return { kind: 'computer', category, target: line, raw, word: pc[0].trim() };
      }
    }
    const found = models(keyword);
    if (found.length === 1) return { ...found[0], kind: 'model' };
    // Shorthand without the series prefix: brands and part words around a bare model number are dropped,
    // a trailing memory size ('16G') too. 4 digits + Ryzen suffix is a Ryzen CPU, 5 digits an Intel CPU,
    // any other 4-digit number a graphics card. raw keeps what remains for the brand filter ('微星 4060').
    const bare = query
      .replace(/^(?:intel|core|amd|ryzen|nvidia|geforce|radeon|英特爾|超微|輝達|華碩|asus|微星|msi|技嘉|gigabyte|映眾|inno3d|索泰|zotac|藍寶石|sapphire|撼訊|powercolor|瀚鎧|xfx|七彩虹|影馳)+/, '')
      .replace(/(?:顯示卡|顯卡|處理器|cpu|gpu)$/, '').replace(/\d{1,2}gb?$/, '');
    // Ryzen suffixes; 'xt' is a Radeon card except on Ryzen 3000 (3600XT), which has no Radeon namesake.
    let short = bare.match(/^([3-9]\d{3})(x3d|xt|x|gt|g|f)$/);
    if (short && (short[2] !== 'xt' || short[1][0] === '3')) {
      return { kind: 'model', category: 'part_cpu', family: short[1], suffix: short[2], model: bare, numeric: true, raw: shortRaw(keyword, short[1]) };
    }
    if ((short = bare.match(/^(1[0-5]\d{3})(kf|ks|k|f|t)?$/))) {
      return { kind: 'model', category: 'part_cpu', family: short[1], suffix: short[2] || '', model: bare, numeric: true, raw: shortRaw(keyword, short[1]) };
    }
    if ((short = bare.match(/^([3-9]\d{3})(tisuper|tis|ti|super|s|xtx|xt|gre)?$/))) {
      const suffix = (short[2] || '').replace(/^s$/, 'super').replace(/^tis$/, 'tisuper');
      return { kind: 'model', category: 'part_gpu', family: short[1], suffix, model: bare, numeric: true, raw: shortRaw(keyword, short[1]) };
    }
    const alias = aliases.find(([, pattern]) => pattern.test(query));
    if (alias) return { kind: 'category', category: alias[0] };
    return partIntent(keyword) || { kind: 'text', category: null };
  }

  // The bare model number of a search target: i5-12400 → 12400, Ryzen 5 5600 → 5600, RTX 4060 → 4060, Ultra 7 265K → 265.
  function modelNumber(target) {
    const family = String(target.family || '');
    if (/^\d{4,5}$/.test(family)) return family;
    return (family.match(/^i[3579](\d{4,5})$/) || family.match(/^ryzen[3579](\d{4})$/) || family.match(/^ultra[3579](\d{3})$/)
      || family.match(/(\d{4})$/) || [])[1] || null;
  }

  // Stores return different listings for 'i5-12400' and 'i512400'. A model search sends both spellings:
  // the user's text plus the other form of the same model (shorthand like '7800x3d' gets its full name).
  function storeQueries(keyword) {
    const target = intent(keyword);
    if (target.kind === 'computer') {
      // A series search also asks for the series it takes in ('i7桌電' → 'Ultra7 桌電') or the other spelling
      // ('R5筆電' ↔ 'Ryzen5 筆電', 'u7筆電' ↔ 'Ultra7 筆電').
      if (target.target.kind === 'series') {
        const { family, tier } = target.target;
        const other = { i: `Ultra${tier}`, u: /ultra/i.test(target.raw) ? `U${tier}` : `Ultra${tier}`, r: /ryzen/i.test(target.raw) ? `R${tier}` : `Ryzen${tier}` }[family];
        return other ? [keyword, `${other} ${target.word}`] : [keyword];
      }
      const text = String(keyword).normalize('NFKC').trim();
      const queries = storeQueries(text.slice(0, text.length - target.word.length).trim());
      return queries.length > 1 ? [keyword, `${queries[1]} ${target.word}`] : [keyword];
    }
    if (target.kind !== 'model') return [keyword];
    // Core Ultra: the full name and the short 'U7-265K' form.
    const ultra = String(target.family || '').match(/^ultra([3579])(\d{3})$/);
    if (ultra) {
      const letters = String(target.suffix || '').toUpperCase();
      const full = `Ultra ${ultra[1]} ${ultra[2]}${letters}`, short = `U${ultra[1]}-${ultra[2]}${letters}`;
      const other = compact(keyword).startsWith('u') && !/ultra/i.test(keyword) ? full : short;
      return [keyword, other];
    }
    let prefix, digits;
    if (target.numeric) {
      digits = target.family;
      if (target.category === 'part_cpu') {
        prefix = digits.length === 5 ? 'i' + ({ 1: '3', 7: '7', 9: '9' }[digits[2]] || '5') : 'R' + ({ 7: '7', 8: '7', 9: '9' }[digits[1]] || '5');
      } else {
        prefix = /^[34]\d{3}$|^50[5-9]0$/.test(digits) ? 'RTX' : 'RX';
      }
    } else {
      [, prefix, digits] = target.family.match(/^(i[3579]|ryzen[3579]|[a-z]+)(\d+)$/) || [];
      if (!digits) return [keyword];
      prefix = prefix.replace(/^ryzen/, 'R').toUpperCase().replace(/^I/, 'i');
    }
    const suffix = ({ ti: 'Ti', super: 'SUPER', tisuper: 'Ti SUPER' })[target.suffix] || String(target.suffix || '').toUpperCase();
    const joined = prefix + digits + suffix.replace(/\s+/g, '');
    const hyphen = target.category === 'part_gpu'
      ? [prefix, digits, ...suffix.split(/\s+/).filter(Boolean)].join('-')
      : `${prefix}-${digits}${suffix}`;
    const other = String(keyword).includes('-') ? joined : hyphen;
    return other.toLowerCase() === String(keyword).toLowerCase() ? [keyword] : [keyword, other];
  }

  // Listings often append sibling models as bare numbers ('i5-12400 12500 12600', 'RTX4080 4080S 4090').
  // Another same-length number from the same series, or the same number with a different suffix,
  // counts as a second model. Numbers glued to letters (LGA1700), inside a part number (08G-P5-3553-KR)
  // or followed by a unit (3200MHz, 2024年) do not.
  function hasSiblingModel(title, target) {
    const number = modelNumber(target);
    if (!number) return false;
    // 'RTX5060 5060Ti4060' lists two cards with no space between them.
    const text = String(title || '').normalize('NFKC').replace(/(Ti|SUPER|XT|S)(?=\d{4})/gi, '$1 ');
    // 'RX 7900 XTX/XT 系列', 'RTX 4070 Ti/SUPER': one number with alternative suffixes.
    if (/\d{4}\s*(?:xtx|xt|ti|super)?\s*\/\s*(?:xtx|xt|ti|super)\b/i.test(text)) return true;
    // A Core Ultra listing that also names an older Intel chip by number ('14600KF電腦Ultra7265K', 'i7-147KF/265K').
    if (/^ultra/.test(target.family) && /(?<![A-Za-z\d.-])1[0-4]\d{2,3}(?:KF|KS|K|F)(?![A-Za-z\d])|\bi[3579]\s*-/i.test(text)) return true;
    for (const match of text.matchAll(/(?<![A-Za-z\d.])(\d{3,5})(?:\s*(Ti\s*SUPER|SUPER|XTX|XT|GRE|Ti)(?![A-Za-z])|([A-Za-z]{0,3}(?:3D)?))(?![A-Za-z\d])/gi)) {
      const [token, digits] = match;
      const letters = match[2] || match[3] || '';
      if (/[A-Za-z0-9]-$/.test(text.slice(0, match.index)) || text[match.index + token.length] === '-') continue;
      if (/^(?:mhz|hz|w|mm|mah|gb|tb|g|t|ms)$/i.test(letters)) continue;
      if (/^\s*(?:年|元|萬|系列|代|核|台|組|片|個|件|入|天|小時|水冷|MHz|Hz|W|mm|GB|TB|G\b|T\b)/i.test(text.slice(match.index + token.length))) continue;
      if (digits.length !== number.length || digits[0] !== number[0]) continue;
      // Core Ultra '270KP' is 270K Plus.
      const suffix = compact(letters).replace(/^s$/, 'super').replace(/^tis$/, 'tisuper').replace(/^(k|kf|hx)p$/, '$1');
      if (digits !== number || suffix !== (target.suffix || '')) return true;
    }
    return false;
  }

  // A computer search by series ('i7桌電'): the listing names an accepted series. Precise search also wants that
  // series alone and one CPU model at most ('i5/i7 可選' and 'i7-13620H/i7-13700H' are several configurations).
  function matchesSeries(title, target, precise) {
    const found = [...series(title)];
    if (!found.some(name => target.accepts.includes(name))) return false;
    if (!precise) return true;
    const cpus = new Set(models(title).filter(m => m.category === 'part_cpu').map(m => m.model));
    return found.every(name => target.accepts.includes(name)) && cpus.size <= 1;
  }

  function matchesModel(title, target, precise) {
    const found = models(title).filter(m => m.category === target.category);
    const matches = found.some(m => (target.numeric ? m.family.replace(/^(?:i[3579]|ryzen[3579]|[a-z]+)/, '') === target.family : m.family === target.family)
      && (precise || target.suffix ? m.suffix === target.suffix : true));
    return matches && (!precise || (new Set(found.map(m => m.model)).size === 1 && !hasSiblingModel(title, target)));
  }

  // Words shown in the exclude box when precise search is on. The matcher already drops these listings; the
  // words let the user see and edit what is left out. Each is a plain substring filter (some expand to
  // synonyms on the server, '筆記型電腦' to 筆電/筆記本/laptop), so none may appear in a listing that belongs.
  const PART_EXCLUDES = {
    part_psu: ['模組線', '伺服器', '組合'],
    part_ram: ['伺服器', 'ECC', '組合'],
    part_motherboard: ['組合', '套餐', '散熱器'],
    part_ssd: ['外接盒', '行動硬碟', '組合'],
    part_hdd: ['外接', '行動硬碟', '固態', '組合'],
    storage: ['外接', '行動硬碟', '組合']
  };
  const COMPUTER_EXCLUDES = {
    whole_pc: ['主機板', '組合包', '超值組'],
    whole_desktop: ['主機板', '組合包', '超值組', '筆記型電腦'],
    whole_laptop: ['主機板', '組合包', '超值組', '電競主機']
  };

  function suggestedExcludes(keyword) {
    const target = intent(keyword);
    if (target.kind === 'part') return PART_EXCLUDES[target.category] || [];
    if (target.kind === 'computer' || (target.kind === 'category' && COMPUTER_EXCLUDES[target.category])) return COMPUTER_EXCLUDES[target.category] || [];
    const category = target.category;
    if (category === 'part_gpu') return ['電競主機', '筆記型電腦', '組裝套餐', '顯卡支架', '顯卡散熱器', '顯卡水冷頭', '不含顯卡', '不含顯示卡', '顯卡空盒'];
    if (category === 'part_cpu') return ['電競主機', '筆記型電腦', '主機板套餐', '升級套餐', '不含CPU', '處理器空盒'];
    return [];
  }

  // Remove only words previously inserted by us. User-entered exclusions survive toggles.
  function updateExcludes(value, previousAutoWords, keyword, enabled) {
    const tokens = String(value || '').split(/[\s,，]+/).filter(Boolean);
    const previous = new Set(previousAutoWords.map(compact));
    const manual = tokens.filter(word => !previous.has(compact(word)));
    const occupied = new Set(manual.map(compact));
    const autoWords = enabled ? suggestedExcludes(keyword).filter(word => !occupied.has(compact(word))) : [];
    return { value: [...manual, ...autoWords].join(' '), autoWords };
  }

  function chipsetPattern() { return new RegExp(CHIPSET.source, 'gi'); }

  function isRecentPttArticle(url, now = Date.now()) {
    const epoch = String(url || '').match(/^https:\/\/www\.ptt\.cc\/bbs\/HardwareSale\/M\.(\d{10})\.A\.[a-f0-9]+\.html$/i);
    const postedAt = epoch ? Number(epoch[1]) * 1000 : NaN;
    return postedAt >= now - 90 * 86_400_000 && postedAt <= now;
  }

  return { compact, models, series, intent, partText, partBrands, chipsetPattern, matchesModel, matchesSeries, storeQueries, suggestedExcludes, updateExcludes, isRecentPttArticle };
});
