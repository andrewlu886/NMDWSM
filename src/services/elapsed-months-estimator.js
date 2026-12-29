const { estimateReleaseDate } = require('./hardware-taxonomy');

const DAY_MS = 24 * 60 * 60 * 1000;
const AVG_MONTH_DAYS = 30.4375;

function stripUrls(text) {
  return String(text || '').replace(/https?:\/\/\S+/gi, ' ');
}

function parseIsoOrFlexibleDate(raw) {
  if (!raw) return null;
  const str = String(raw).trim();
  const parsed = Date.parse(str);
  if (Number.isFinite(parsed)) return new Date(parsed);
  return null;
}

function makeDate(year, month, day = 15) {
  if (!Number.isInteger(year) || !Number.isInteger(month)) return null;
  if (year < 2015 || year > 2036 || month < 1 || month > 12) return null;
  const safeDay = Math.min(Math.max(Number(day) || 15, 1), 28);
  return new Date(Date.UTC(year, month - 1, safeDay));
}

function extractDatesFromText(text) {
  const clean = stripUrls(text).normalize('NFKC');
  const results = [];
  const patterns = [
    // YYYY/MM/DD, YYYY-MM-DD, YYYY.MM.DD, YYYY年M月D日
    {
      re: /(20[123]\d)\s*(?:[\/\-.]|年)\s*(1[0-2]|0?[1-9])(?:\s*(?:[\/\-.]|月)\s*(3[01]|[12]\d|0?[1-9])日?)?/g,
      parse: m => makeDate(Number(m[1]), Number(m[2]), m[3] ? Number(m[3]) : 15)
    },
    // YYYY M月 (e.g. 2025 8月)
    {
      re: /(20[123]\d)\s+(1[0-2]|0?[1-9])\s*月/g,
      parse: m => makeDate(Number(m[1]), Number(m[2]), 15)
    },
    // YYYYMMDD compact (e.g. 20300817)
    {
      re: /(?<!\d)(20[123]\d)(1[0-2]|0[1-9])(3[01]|[12]\d|0[1-9])(?!\d)/g,
      parse: m => makeDate(Number(m[1]), Number(m[2]), Number(m[3]))
    },
    // 民國年 108~125 (e.g. 113/05/01, 113年5月, 115.03)
    {
      re: /(?<!\d)(1[012]\d)\s*(?:[\/\-.]|年)\s*(1[0-2]|0?[1-9])(?:\s*(?:[\/\-.]|月)\s*(3[01]|[12]\d|0?[1-9])日?)?/g,
      parse: m => makeDate(Number(m[1]) + 1911, Number(m[2]), m[3] ? Number(m[3]) : 15)
    }
  ];

  for (const { re, parse } of patterns) {
    let match;
    while ((match = re.exec(clean)) !== null) {
      const date = parse(match);
      if (date) {
        results.push({ date, index: match.index, raw: match[0] });
      }
    }
  }
  results.sort((a, b) => a.index - b.index);
  return results;
}

function diffMonths(laterDate, earlierDate) {
  return (laterDate.getTime() - earlierDate.getTime()) / (AVG_MONTH_DAYS * DAY_MS);
}

function narrowTextByCategory(text, category) {
  const clean = stripUrls(text);
  const lines = clean.split(/\r?\n/).map(l => l.trim()).filter(Boolean);
  if (lines.length <= 1) return clean;
  const catRe = {
    cpu: /\b(?:cpu|處理器|i[3579]|ryzen|r[3579]|ultra)\b/i,
    gpu: /\b(?:gpu|顯卡|顯示卡|rtx|gtx|rx\s*\d{3,4})\b/i,
    motherboard: /\b(?:mb|主板|主機板|[abhqwzx]\d{3})\b/i,
    ram: /\b(?:ram|記憶體|ddr[45])\b/i
  }[category];
  if (!catRe) return clean;
  const matchedLines = lines.filter(line => catRe.test(line));
  return matchedLines.length ? matchedLines.join('\n') : clean;
}

function detectTotalWarrantyMonths(text, category) {
  const clean = stripUrls(text).normalize('NFKC');
  if (/[五5]\s*年保|保固\s*[五5]\s*年|註冊\s*[五5]\s*年|延保至?\s*[五5]\s*年/.test(clean)) return 60;
  if (/[四4]\s*年保|保固\s*[四4]\s*年|註冊\s*[四4]\s*年|延保至?\s*[四4]\s*年/.test(clean)) return 48;
  if (/[三3]\s*年保|保固\s*[三3]\s*年/.test(clean)) return 36;
  if (/[二兩2]\s*年保|保固\s*[二兩2]\s*年/.test(clean)) return 24;
  if (/[一1]\s*年保|保固\s*[一1]\s*年/.test(clean)) return 12;
  if (category === 'ram') return null;
  return 36;
}

function parseExplicitUsageMonths(text) {
  const clean = stripUrls(text).normalize('NFKC');
  if (/全新未拆|全新未開封|未拆封|未上機|未上電/.test(clean)) return 0.5;
  if (/使用半年|用了半年|約半年/.test(clean)) return 6;
  const monthMatch = clean.match(/(?:使用|用了|上機|購入約|買來約)\s*(?:約|不到|近)?\s*(\d{1,2}(?:\.\d)?)\s*個?月/);
  if (monthMatch) {
    const val = Number(monthMatch[1]);
    if (Number.isFinite(val) && val >= 0 && val <= 120) return val;
  }
  const yearMatch = clean.match(/(?:使用|用了|上機)\s*(?:約|不到|近)?\s*(\d(?:\.\d)?)\s*年(?!保)/);
  if (yearMatch) {
    const val = Number(yearMatch[1]) * 12;
    if (Number.isFinite(val) && val >= 0 && val <= 120) return val;
  }
  return null;
}

/**
 * 三階 elapsed_months 換算器：
 * 1. purchase_date (weight 1.0): 明確購買日期
 * 2. warranty_expiry (weight 0.85): 保固到期日 / 剩餘保固 / 明確使用期間 / 全新未拆
 * 3. release_date (weight 0.50): 依型號上市日推定
 */
function estimateElapsedMonths({
  category,
  model = '',
  series = '',
  releaseYear = null,
  soldAt = null,
  postDate = null,
  firstObservedAt = null,
  purchaseDateRaw = '',
  warrantyRaw = '',
  conditionRaw = ''
}) {
  const refDate = parseIsoOrFlexibleDate(soldAt)
    || parseIsoOrFlexibleDate(postDate)
    || parseIsoOrFlexibleDate(firstObservedAt);
  if (!refDate) return null;

  const soldAtIso = refDate.toISOString();
  const focusedWarranty = narrowTextByCategory(warrantyRaw, category);
  const focusedCondition = narrowTextByCategory(conditionRaw, category);
  const combinedFocused = `${focusedWarranty}\n${focusedCondition}`;

  // 第 1 階：明確購買日期
  // 1a. 先從 focusedWarranty 找「購入(YYYY/MM/DD)」這類指定該類別的購買日期，若無再從 purchaseDateRaw 找
  const purchaseCandidates = [];
  if (focusedWarranty && focusedWarranty !== stripUrls(warrantyRaw)) {
    const buyRe = /(?:購入|購買|買於|購於|發票)[^0-9]{0,12}((?:20[123]\d|1[012]\d)[\s\/\-年.]+(?:1[0-2]|0?[1-9])(?:[\s\/\-月.]+(?:3[01]|[12]\d|0?[1-9]))?)/g;
    let m;
    while ((m = buyRe.exec(focusedWarranty.normalize('NFKC'))) !== null) {
      for (const d of extractDatesFromText(m[1])) purchaseCandidates.push(d.date);
    }
  }
  if (!purchaseCandidates.length && purchaseDateRaw) {
    for (const d of extractDatesFromText(purchaseDateRaw)) purchaseCandidates.push(d.date);
  }
  if (!purchaseCandidates.length) {
    const textForBuy = combinedFocused.normalize('NFKC');
    const buyContexts = [
      ...textForBuy.matchAll(/((?:20[123]\d|1[012]\d)[\s\/\-年.]+(?:1[0-2]|0?[1-9])(?:[\s\/\-月.]+(?:3[01]|[12]\d|0?[1-9])日?)?)\s*(?:購入|購買|購於|買於|購自|出廠|原價屋|欣亞|pchome|momo|蝦皮)/gi),
      ...textForBuy.matchAll(/(?:購入|購買|購於|買於|購自|發票日期)\s*[:：(（]?\s*((?:20[123]\d|1[012]\d)[\s\/\-年.]+(?:1[0-2]|0?[1-9])(?:[\s\/\-月.]+(?:3[01]|[12]\d|0?[1-9])日?)?)/gi)
    ];
    for (const m of buyContexts) {
      for (const d of extractDatesFromText(m[1])) purchaseCandidates.push(d.date);
    }
  }

  for (const pDate of purchaseCandidates) {
    const months = diffMonths(refDate, pDate);
    if (months >= -0.6 && months <= 120) {
      return {
        elapsedMonths: Number(Math.max(0, months).toFixed(1)),
        elapsedSource: 'purchase_date',
        weight: 1.0,
        soldAt: soldAtIso
      };
    }
  }

  // 第 2 階：保固到期日 / 過保年月 / 剩餘保固 / 明確使用時間
  const totalWarrantyMonths = detectTotalWarrantyMonths(combinedFocused, category);
  if (totalWarrantyMonths) {
    const normFocused = stripUrls(combinedFocused).normalize('NFKC');
    const expiryContexts = [
      ...normFocused.matchAll(/(?:保固期?[到至]|保[到至]|原廠保固?[到至]?|保內[到至])\s*[:：(（]?\s*((?:20[123]\d|1[012]\d)(?:[\s\/\-年.]+(?:1[0-2]|0?[1-9])(?:[\s\/\-月.]+(?:3[01]|[12]\d|0?[1-9])日?)?|(?:1[0-2]|0[1-9])(?:3[01]|[12]\d|0[1-9])))/gi),
      ...normFocused.matchAll(/((?:20[123]\d|1[012]\d)[\s\/\-年.]+(?:1[0-2]|0?[1-9])(?:[\s\/\-月.]+(?:3[01]|[12]\d|0?[1-9])日?)?)\s*(?:過保|到期|保固到期)/gi)
    ];
    for (const m of expiryContexts) {
      const dates = extractDatesFromText(m[1]);
      for (const { date: expiryDate } of dates) {
        const remaining = diffMonths(expiryDate, refDate);
        let inferredTotal = totalWarrantyMonths;
        // 顯示卡／主機板註冊延保常見為 48 或 60 個月
        if (remaining > inferredTotal && remaining <= 48.6) inferredTotal = 48;
        else if (remaining > 48.6 && remaining <= 60.6) inferredTotal = 60;
        const elapsed = inferredTotal - remaining;
        if (elapsed >= -0.6 && elapsed <= 120) {
          return {
            elapsedMonths: Number(Math.max(0, elapsed).toFixed(1)),
            elapsedSource: 'warranty_expiry',
            weight: 0.85,
            soldAt: soldAtIso
          };
        }
      }
    }

    // 剩餘保固月數／年數
    const remYear = normFocused.match(/(?:剩餘?保固?|保固還?剩)\s*(?:約)?\s*(\d(?:\.\d)?)\s*年/);
    if (remYear) {
      const elapsed = totalWarrantyMonths - Number(remYear[1]) * 12;
      if (elapsed >= 0 && elapsed <= 120) {
        return {
          elapsedMonths: Number(elapsed.toFixed(1)),
          elapsedSource: 'warranty_expiry',
          weight: 0.85,
          soldAt: soldAtIso
        };
      }
    }
    const remMonth = normFocused.match(/(?:剩餘?保固?|保固還?剩)\s*(?:約)?\s*(\d{1,2})\s*個?月/);
    if (remMonth) {
      const elapsed = totalWarrantyMonths - Number(remMonth[1]);
      if (elapsed >= 0 && elapsed <= 120) {
        return {
          elapsedMonths: Number(elapsed.toFixed(1)),
          elapsedSource: 'warranty_expiry',
          weight: 0.85,
          soldAt: soldAtIso
        };
      }
    }
  }

  const explicitUsage = parseExplicitUsageMonths(combinedFocused);
  if (explicitUsage !== null) {
    return {
      elapsedMonths: Number(explicitUsage.toFixed(1)),
      elapsedSource: 'warranty_expiry',
      weight: 0.85,
      soldAt: soldAtIso
    };
  }

  // 第 3 階：上市日推定（權重降為 0.50）
  const releaseIso = estimateReleaseDate({ category, model, series, releaseYear });
  if (releaseIso) {
    const releaseDate = new Date(releaseIso);
    const monthsSinceRelease = diffMonths(refDate, releaseDate);
    if (monthsSinceRelease >= 0) {
      const isExpiredHint = /已過保|皆過保|過保|無保/.test(combinedFocused);
      const baseEstimate = isExpiredHint
        ? Math.max(36, monthsSinceRelease)
        : Math.max(1, monthsSinceRelease * 0.75);
      const bounded = Math.min(96, Math.max(1, baseEstimate));
      return {
        elapsedMonths: Number(bounded.toFixed(1)),
        elapsedSource: 'release_date',
        weight: 0.5,
        soldAt: soldAtIso
      };
    }
  }

  return null;
}

module.exports = {
  estimateElapsedMonths,
  extractDatesFromText,
  stripUrls
};
