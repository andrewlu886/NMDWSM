// 硬體晶片家族、陣營、世代與上市日期推斷工具。
// 供冷啟動三層分層代理（同晶片家族 → 同晶片陣營／平台同世代 → 既有公式）與三階 elapsed_months 換算使用。

function normalizeGenNumber(category, gen, modelText, seriesText) {
  if (Number.isFinite(Number(gen)) && Number(gen) > 0) {
    const n = Number(gen);
    if (category === 'gpu' && n < 100) return n * 1000;
    return n;
  }
  const combined = `${modelText} ${seriesText}`.toUpperCase();
  if (category === 'gpu') {
    const rtx = combined.match(/(?<![A-Z0-9])(?:RTX|GTX)\s*-?\s*(\d)(\d{3})(?!\d)/);
    if (rtx) return Number(rtx[1]) * 1000;
    const rx4 = combined.match(/(?<![A-Z0-9])RX\s*-?\s*(\d)(\d{3})(?!\d)/);
    if (rx4) return Number(rx4[1]) * 1000;
    const rx3 = combined.match(/(?<![A-Z0-9])RX\s*-?\s*(\d)(\d{2})(?!\d)/);
    if (rx3) return Number(rx3[1]) * 100;
    const arc = combined.match(/(?<![A-Z0-9])ARC\s*([AB])\d{3}(?!\d)/);
    if (arc) return arc[1] === 'B' ? 2000 : 1000;
    return null;
  }
  if (category === 'cpu') {
    if (/ULTRA\s*[3579]\s*2\d{2}/.test(combined)) return 15;
    const core = combined.match(/I[3579][\s-]*(\d{2})\d{3}/);
    if (core) return Number(core[1]);
    const ryzen = combined.match(/(?:RYZEN|R)\s*[3579][\s-]*(\d)\d{3}/);
    if (ryzen) return Number(ryzen[1]) * 1000;
    return null;
  }
  if (category === 'motherboard') {
    if (/AM5/.test(combined)) return 5;
    if (/AM4/.test(combined)) return 4;
    if (/LGA\s*1851/.test(combined)) return 1851;
    if (/LGA\s*1700/.test(combined)) return 1700;
    const chip = combined.match(/(?<![A-Z0-9])([ABHQWXZ])(\d)(\d)(\d)(E?)(?!\d)/);
    if (chip) {
      const [, letter, g, tens] = chip;
      const isAmd = letter === 'A' || letter === 'X' || (letter === 'B' && tens !== '6');
      if (isAmd) return Number(g) >= 6 ? 5 : 4;
      return g === '8' ? 1851 : 1700;
    }
    return null;
  }
  if (category === 'ram') {
    const ddr = combined.match(/DDR([345])/);
    return ddr ? Number(ddr[1]) : null;
  }
  return null;
}

function extractGpuTaxonomy(modelText, seriesText, manufacturer, rawGen, rawVramGb) {
  const upper = `${modelText} ${seriesText}`.normalize('NFKC').toUpperCase();
  let chipVendor = null;
  let chipFamily = null;

  const nvidia = upper.match(/(?<![A-Z0-9])(RTX|GTX)\s*-?\s*(\d{3,4})(?:\s*-?\s*(TI\s*SUPER|SUPER|TI)(?![A-Z0-9]))?/);
  if (nvidia) {
    chipVendor = 'NVIDIA';
    const suffix = nvidia[3] ? ` ${nvidia[3].replace(/\s+/g, ' ').trim()}` : '';
    chipFamily = `${nvidia[1]} ${nvidia[2]}${suffix}`;
  } else {
    const amd = upper.match(/(?<![A-Z0-9])RX\s*-?\s*(\d{3,4})(?:\s*-?\s*(XTX|XT|GRE)(?![A-Z0-9]))?/);
    if (amd) {
      chipVendor = 'AMD';
      const suffix = amd[2] ? ` ${amd[2]}` : '';
      chipFamily = `RX ${amd[1]}${suffix}`;
    } else {
      const arc = upper.match(/(?<![A-Z0-9])ARC\s*-?\s*([AB]\d{3})(?![A-Z0-9])/);
      if (arc) {
        chipVendor = 'Intel';
        chipFamily = `ARC ${arc[1]}`;
      } else if (manufacturer === 'NVIDIA' || manufacturer === 'AMD' || manufacturer === 'Intel') {
        chipVendor = manufacturer;
      }
    }
  }

  let vramGb = Number.isFinite(Number(rawVramGb)) && Number(rawVramGb) > 0 ? Number(rawVramGb) : null;
  if (vramGb == null) {
    const vm = upper.match(/(?<![A-Z0-9])O?(\d{1,2})\s*GB?(?![A-Z0-9])/);
    if (vm) vramGb = Number(vm[1]);
  }

  const gen = normalizeGenNumber('gpu', rawGen, modelText, seriesText);
  return { chipVendor, chipFamily, gen, vramGb };
}

function extractCpuTaxonomy(modelText, seriesText, manufacturer, rawGen) {
  const upper = `${modelText} ${seriesText}`.normalize('NFKC').toUpperCase();
  let chipVendor = null;
  let chipFamily = null;

  const ultra = upper.match(/ULTRA\s*([3579])\s*(\d{3})/);
  if (ultra) {
    chipVendor = 'Intel';
    chipFamily = `CORE ULTRA ${ultra[1]} 200S`;
  } else {
    const core = upper.match(/I([3579])[\s-]*(\d{2})\d{3}/);
    if (core) {
      chipVendor = 'Intel';
      chipFamily = `CORE I${core[1]} ${core[2]}TH`;
    } else {
      const ryzen = upper.match(/(?:RYZEN|R)\s*([3579])[\s-]*(\d)\d{3}([A-Z0-9]*)/);
      if (ryzen) {
        chipVendor = 'AMD';
        const isX3d = /X3D/.test(ryzen[3] || '');
        chipFamily = `RYZEN ${ryzen[1]} ${ryzen[2]}000${isX3d ? 'X3D' : ''}`;
      } else if (manufacturer === 'Intel' || manufacturer === 'AMD') {
        chipVendor = manufacturer;
      }
    }
  }

  const gen = normalizeGenNumber('cpu', rawGen, modelText, seriesText);
  return { chipVendor, chipFamily, gen, vramGb: null };
}

function extractMotherboardTaxonomy(modelText, seriesText, manufacturer, rawGen) {
  const upper = `${modelText} ${seriesText}`.normalize('NFKC').toUpperCase();
  const chip = upper.match(/(?<![A-Z0-9])([ABHQWXZ])(\d)(\d)(\d)(E?)(?!\d)/);
  let chipFamily = null;
  let chipVendor = null;

  if (chip) {
    const [, letter, g, tens, ones, extreme] = chip;
    chipFamily = `${letter}${g}${tens}${ones}${extreme}`;
    const isAmd = letter === 'A' || letter === 'X' || (letter === 'B' && tens !== '6');
    if (isAmd) {
      chipVendor = Number(g) >= 6 ? 'AMD AM5' : 'AMD AM4';
    } else {
      chipVendor = g === '8' ? 'Intel LGA1851' : 'Intel LGA1700';
    }
  } else {
    if (/AM5/.test(upper)) chipVendor = 'AMD AM5';
    else if (/AM4/.test(upper)) chipVendor = 'AMD AM4';
    else if (/LGA\s*1851/.test(upper)) chipVendor = 'Intel LGA1851';
    else if (/LGA\s*1700/.test(upper)) chipVendor = 'Intel LGA1700';
    else if (manufacturer === 'AMD' || manufacturer === 'Intel') chipVendor = manufacturer;
  }

  const gen = normalizeGenNumber('motherboard', rawGen, modelText, seriesText);
  return { chipVendor, chipFamily, gen, vramGb: null };
}

function extractRamTaxonomy(modelText, seriesText, _manufacturer, rawGen) {
  const upper = `${modelText} ${seriesText}`.normalize('NFKC').toUpperCase();
  const ddr = upper.match(/DDR([345])(?:[\s-]*(\d{4}))?/);
  let chipVendor = null;
  let chipFamily = null;
  if (ddr) {
    chipVendor = `DDR${ddr[1]}`;
    chipFamily = ddr[2] ? `DDR${ddr[1]}-${ddr[2]}` : `DDR${ddr[1]}`;
  }
  const gen = normalizeGenNumber('ram', rawGen, modelText, seriesText);
  return { chipVendor, chipFamily, gen, vramGb: null };
}

function extractHardwareTaxonomy({ category, model = '', manufacturer = '', series = '', gen = null, vramGb = null }) {
  const cat = String(category || '').toLowerCase();
  if (cat === 'gpu') return extractGpuTaxonomy(model, series, manufacturer, gen, vramGb);
  if (cat === 'cpu') return extractCpuTaxonomy(model, series, manufacturer, gen);
  if (cat === 'motherboard') return extractMotherboardTaxonomy(model, series, manufacturer, gen);
  if (cat === 'ram') return extractRamTaxonomy(model, series, manufacturer, gen);

  // 未傳 category 時（例如部分單元測試僅傳入 model 與 gen），嘗試依型號自動識別。
  const upper = String(model || '').toUpperCase();
  if (/\b(?:RTX|GTX|RX|ARC)\b/.test(upper)) return extractGpuTaxonomy(model, series, manufacturer, gen, vramGb);
  if (/\b(?:RYZEN|CORE|ULTRA|I[3579]-?\d{4})\b/.test(upper)) return extractCpuTaxonomy(model, series, manufacturer, gen);
  if (/\bDDR[345]\b/.test(upper)) return extractRamTaxonomy(model, series, manufacturer, gen);
  return {
    chipVendor: manufacturer || null,
    chipFamily: null,
    gen: Number.isFinite(Number(gen)) ? Number(gen) : null,
    vramGb: Number.isFinite(Number(vramGb)) ? Number(vramGb) : null
  };
}

function estimateReleaseDate({ category, model = '', series = '', releaseYear = null }) {
  if (Number.isInteger(releaseYear) && releaseYear >= 2015 && releaseYear <= 2030) {
    return `${releaseYear}-06-01`;
  }
  const tax = extractHardwareTaxonomy({ category, model, series });
  if (category === 'gpu') {
    if (tax.gen === 5000) return '2025-03-01';
    if (tax.gen === 4000) return /SUPER/.test(tax.chipFamily || '') ? '2024-01-15' : '2023-05-01';
    if (tax.gen === 3000) return '2021-02-01';
    if (tax.gen === 9000) return '2025-03-01';
    if (tax.gen === 7000) return '2023-06-01';
    if (tax.gen === 6000) return '2021-06-01';
  }
  if (category === 'cpu') {
    if (tax.chipVendor === 'Intel') {
      if (tax.gen === 15) return '2024-10-24';
      if (tax.gen === 14) return '2023-10-17';
      if (tax.gen === 13) return '2022-10-20';
      if (tax.gen === 12) return '2021-11-04';
    }
    if (tax.chipVendor === 'AMD') {
      if (tax.gen === 9000) return '2024-08-15';
      if (tax.gen === 8000) return '2024-01-31';
      if (tax.gen === 7000) return '2022-11-01';
      if (tax.gen === 5000) return '2021-03-01';
      if (tax.gen === 4000) return '2021-01-01';
      if (tax.gen === 3000) return '2019-07-07';
    }
  }
  if (category === 'motherboard') {
    if (tax.chipVendor === 'AMD AM5') return /^[ABX]8/.test(tax.chipFamily || '') ? '2024-10-01' : '2022-10-01';
    if (tax.chipVendor === 'AMD AM4') return '2020-06-16';
    if (tax.chipVendor === 'Intel LGA1851') return '2024-10-24';
    if (tax.chipVendor === 'Intel LGA1700') return /^[BHZW]7/.test(tax.chipFamily || '') ? '2023-01-03' : '2021-11-04';
  }
  if (category === 'ram') {
    if (tax.chipVendor === 'DDR5') return '2023-06-01';
    if (tax.chipVendor === 'DDR4') return '2020-06-01';
  }
  return null;
}

module.exports = {
  extractHardwareTaxonomy,
  estimateReleaseDate
};
