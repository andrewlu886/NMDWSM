const { amdGpuPricingModels } = require('./amd-gpu-pricing');
const { intelCpuPricingModels } = require('./intel-cpu-pricing');

const cpuModels = [
  [2021, 'Intel', 'Core 12th Gen', 'Core i3-12100'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i3-12100F'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12400'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12400F'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12500'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12600'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12600K'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i5-12600KF'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i7-12700'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i7-12700F'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i7-12700K'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i7-12700KF'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i9-12900'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i9-12900F'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i9-12900K'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i9-12900KF'],
  [2021, 'Intel', 'Core 12th Gen', 'Core i9-12900KS'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i3-13100'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i3-13100F'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13400'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13400F'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13500'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13600'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13600K'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i5-13600KF'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i7-13700'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i7-13700F'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i7-13700K'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i7-13700KF'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i9-13900'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i9-13900F'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i9-13900K'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i9-13900KF'],
  [2022, 'Intel', 'Core 13th Gen', 'Core i9-13900KS'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i3-14100'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i3-14100F'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14400'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14400F'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14500'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14600'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14600K'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i5-14600KF'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i7-14700'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i7-14700F'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i7-14700K'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i7-14700KF'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i9-14900'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i9-14900F'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i9-14900K'],
  [2023, 'Intel', 'Core 14th Gen', 'Core i9-14900KF'],
  [2024, 'Intel', 'Core 14th Gen', 'Core i9-14900KS'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 5 225'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 5 225F'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 5 235'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 5 245'],
  [2024, 'Intel', 'Core Ultra 200S', 'Core Ultra 5 245K'],
  [2024, 'Intel', 'Core Ultra 200S', 'Core Ultra 5 245KF'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 7 265'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 7 265F'],
  [2024, 'Intel', 'Core Ultra 200S', 'Core Ultra 7 265K'],
  [2024, 'Intel', 'Core Ultra 200S', 'Core Ultra 7 265KF'],
  [2025, 'Intel', 'Core Ultra 200S Non-K', 'Core Ultra 9 285'],
  [2024, 'Intel', 'Core Ultra 200S', 'Core Ultra 9 285K'],
  [2026, 'Intel', 'Core Ultra 200S Plus', 'Core Ultra 5 250K Plus'],
  [2026, 'Intel', 'Core Ultra 200S Plus', 'Core Ultra 5 250KF Plus'],
  [2026, 'Intel', 'Core Ultra 200S Plus', 'Core Ultra 7 270K Plus'],
  [2020, 'AMD', 'Ryzen 5000', 'Ryzen 5 5600X'],
  [2020, 'AMD', 'Ryzen 5000', 'Ryzen 7 5800X'],
  [2020, 'AMD', 'Ryzen 5000', 'Ryzen 9 5900X'],
  [2020, 'AMD', 'Ryzen 5000', 'Ryzen 9 5950X'],
  [2022, 'AMD', 'Ryzen 5000X3D', 'Ryzen 7 5800X3D'],
  [2022, 'AMD', 'Ryzen 7000', 'Ryzen 5 7600X'],
  [2022, 'AMD', 'Ryzen 7000', 'Ryzen 7 7700X'],
  [2022, 'AMD', 'Ryzen 7000', 'Ryzen 9 7950X'],
  [2023, 'AMD', 'Ryzen 7000X3D', 'Ryzen 7 7800X3D'],
  [2023, 'AMD', 'Ryzen 7000X3D', 'Ryzen 9 7950X3D'],
  [2024, 'AMD', 'Ryzen 8000G', 'Ryzen 5 8600G'],
  [2024, 'AMD', 'Ryzen 8000G', 'Ryzen 7 8700G'],
  [2024, 'AMD', 'Ryzen 9000', 'Ryzen 5 9600X'],
  [2024, 'AMD', 'Ryzen 9000', 'Ryzen 7 9700X'],
  [2024, 'AMD', 'Ryzen 9000', 'Ryzen 9 9900X'],
  [2024, 'AMD', 'Ryzen 9000', 'Ryzen 9 9950X'],
  [2024, 'AMD', 'Ryzen 9000X3D', 'Ryzen 7 9800X3D'],
  [2025, 'AMD', 'Ryzen 9000X3D', 'Ryzen 9 9900X3D'],
  [2025, 'AMD', 'Ryzen 9000X3D', 'Ryzen 9 9950X3D'],
  [2026, 'AMD', 'Ryzen 9000G / APU', 'Ryzen 7 9700G']
];

const gpuModels = [
  [2022, 'NVIDIA', 'GeForce RTX 30', 'RTX 3050'],
  [2021, 'NVIDIA', 'GeForce RTX 30', 'RTX 3060 12GB'],
  [2020, 'NVIDIA', 'GeForce RTX 30', 'RTX 3060 Ti'],
  [2020, 'NVIDIA', 'GeForce RTX 30', 'RTX 3070'],
  [2021, 'NVIDIA', 'GeForce RTX 30', 'RTX 3070 Ti'],
  [2020, 'NVIDIA', 'GeForce RTX 30', 'RTX 3080'],
  [2021, 'NVIDIA', 'GeForce RTX 30', 'RTX 3080 Ti'],
  [2020, 'NVIDIA', 'GeForce RTX 30', 'RTX 3090'],
  [2022, 'NVIDIA', 'GeForce RTX 30', 'RTX 3090 Ti'],
  [2023, 'NVIDIA', 'GeForce RTX 40', 'RTX 4060'],
  [2023, 'NVIDIA', 'GeForce RTX 40', 'RTX 4060 Ti'],
  [2023, 'NVIDIA', 'GeForce RTX 40', 'RTX 4070'],
  [2024, 'NVIDIA', 'GeForce RTX 40 Super', 'RTX 4070 Super'],
  [2023, 'NVIDIA', 'GeForce RTX 40', 'RTX 4070 Ti'],
  [2024, 'NVIDIA', 'GeForce RTX 40 Super', 'RTX 4070 Ti Super'],
  [2022, 'NVIDIA', 'GeForce RTX 40', 'RTX 4080'],
  [2024, 'NVIDIA', 'GeForce RTX 40 Super', 'RTX 4080 Super'],
  [2022, 'NVIDIA', 'GeForce RTX 40', 'RTX 4090'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5050'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5060'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5060 Ti'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5070'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5070 Ti'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5080'],
  [2025, 'NVIDIA', 'GeForce RTX 50', 'RTX 5090'],
  [2022, 'AMD', 'Radeon RX 6000', 'RX 6500 XT'],
  [2021, 'AMD', 'Radeon RX 6000', 'RX 6600'],
  [2021, 'AMD', 'Radeon RX 6000', 'RX 6600 XT'],
  [2021, 'AMD', 'Radeon RX 6000', 'RX 6700 XT'],
  [2020, 'AMD', 'Radeon RX 6000', 'RX 6800'],
  [2020, 'AMD', 'Radeon RX 6000', 'RX 6800 XT'],
  [2020, 'AMD', 'Radeon RX 6000', 'RX 6900 XT'],
  [2023, 'AMD', 'Radeon RX 7000', 'RX 7600'],
  [2024, 'AMD', 'Radeon RX 7000', 'RX 7600 XT'],
  [2023, 'AMD', 'Radeon RX 7000', 'RX 7700 XT'],
  [2023, 'AMD', 'Radeon RX 7000', 'RX 7800 XT'],
  [2022, 'AMD', 'Radeon RX 7000', 'RX 7900 XT'],
  [2022, 'AMD', 'Radeon RX 7000', 'RX 7900 XTX'],
  [2025, 'AMD', 'Radeon RX 9000', 'RX 9060 XT'],
  [2025, 'AMD', 'Radeon RX 9000', 'RX 9070'],
  [2025, 'AMD', 'Radeon RX 9000', 'RX 9070 XT']
];

const gpuModelKeys = new Set(gpuModels.map(([, manufacturer, , canonicalModel]) => `${manufacturer}:${canonicalModel}`));
for (const item of amdGpuPricingModels) {
  const key = `AMD:${item.canonicalModel}`;
  if (gpuModelKeys.has(key)) continue;
  const series = item.generation === 9
    ? 'Radeon RX 9000'
    : item.generation === 7
      ? 'Radeon RX 7000'
      : item.generation === 6
        ? 'Radeon RX 6000'
        : item.generation === 5
          ? 'Radeon RX 5000'
          : 'Radeon RX 500';
  gpuModels.push([item.releaseYear, 'AMD', series, item.canonicalModel]);
  gpuModelKeys.add(key);
}

const hardwareModels = [
  ...cpuModels.map(([releaseYear, manufacturer, series, canonicalModel]) => ({
    category: 'cpu', manufacturer, series, canonicalModel, releaseYear
  })),
  ...gpuModels.map(([releaseYear, manufacturer, series, canonicalModel]) => ({
    category: 'gpu', manufacturer, series, canonicalModel, releaseYear
  }))
];

const brandAliases = {
  Intel: ['Intel', '英特爾'],
  AMD: ['AMD', '超微'],
  NVIDIA: ['NVIDIA', 'GeForce'],
  ASUS: ['ASUS', '華碩', 'ROG'],
  GIGABYTE: ['GIGABYTE', '技嘉', 'AORUS'],
  MSI: ['MSI', '微星'],
  ZOTAC: ['ZOTAC', '索泰'],
  ASRock: ['ASRock', '華擎'],
  PowerColor: ['PowerColor', '撼訊'],
  PNY: ['PNY'],
  SAPPHIRE: ['SAPPHIRE', '藍寶石'],
  INNO3D: ['INNO3D', '映眾'],
  EVGA: ['EVGA', '艾維克'],
  Acer: ['Acer', '宏碁'],
  ADATA: ['ADATA', '威剛', 'XPG'],
  Kingston: ['Kingston', '金士頓', 'FURY'],
  Crucial: ['Crucial', 'Micron', '美光'],
  Corsair: ['Corsair', '海盜船'],
  'G.SKILL': ['G.SKILL', 'GSKILL', '芝奇'],
  KLEVV: ['KLEVV', '科賦'],
  Team: ['Team', 'TeamGroup', '十銓'],
  NZXT: ['NZXT', '恩傑'],
  UMAX: ['UMAX', '世成'],
  BIWIN: ['BIWIN', '佰維']
};

const warrantyRules = [
  { key: 'DEFAULT-CPU', category: 'cpu', matchType: 'category_default', warrantyType: 'months', baseMonths: 36, priority: 10 },
  { key: 'DEFAULT-GPU', category: 'gpu', matchType: 'category_default', warrantyType: 'months', baseMonths: 36, priority: 10 },
  { key: 'DEFAULT-MB', category: 'motherboard', matchType: 'category_default', warrantyType: 'months', baseMonths: 36, priority: 10 },
  { key: 'DEFAULT-RAM', category: 'ram', matchType: 'category_default', warrantyType: 'limited_lifetime', baseMonths: null, priority: 10 },
  { key: 'DEFAULT-MOUSE', category: 'mouse', matchType: 'category_default', warrantyType: 'months', baseMonths: 24, priority: 10 },
  { key: 'DEFAULT-KEYBOARD', category: 'keyboard', matchType: 'category_default', warrantyType: 'months', baseMonths: 24, priority: 10 },
  { key: 'INTEL-CPU', category: 'cpu', brand: 'Intel', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://supporttickets.intel.com/warrantyinfo' },
  { key: 'AMD-CPU', category: 'cpu', brand: 'AMD', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.amd.com/en/resources/support-articles/warranty/consumer-processor-in-a-box.html' },
  { key: 'INTEL-265K', category: 'cpu', brand: 'Intel', matchType: 'exact_model', matchValue: 'Core Ultra 7 265K', warrantyType: 'months', baseMonths: 36, priority: 100, sourceUrl: 'https://supporttickets.intel.com/warrantyinfo' },
  { key: 'ASUS-GPU', category: 'gpu', brand: 'ASUS', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.asus.com/support/images/upload/warranty/tw_Graphic%20Card.pdf' },
  { key: 'GIGABYTE-GPU', category: 'gpu', brand: 'GIGABYTE', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.gigabyte.com/tw/Support/Consumer/Warranty/Graphics-Card' },
  { key: 'MSI-GPU', category: 'gpu', brand: 'MSI', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://tw.msi.com/Landing/tw-warranty' },
  { key: 'ASROCK-GPU', category: 'gpu', brand: 'ASRock', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.asrock.com/support/index.tw.asp?cat=RMA' },
  { key: 'POWERCOLOR-GPU', category: 'gpu', brand: 'PowerColor', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.powercolor.com/tw/faq59.htm' },
  { key: 'PNY-GPU', category: 'gpu', brand: 'PNY', matchType: 'brand_category', warrantyType: 'months', baseMonths: 36, priority: 30, sourceUrl: 'https://www.pny.com.tw/support' },
  { key: 'ZOTAC-RTX30', category: 'gpu', brand: 'ZOTAC', matchType: 'series', matchValue: 'GeForce RTX 30', warrantyType: 'months', baseMonths: 36, extensionMonths: 12, registrationRequired: true, priority: 60, sourceUrl: 'https://www.zotac.com/tw/page/product-warranty-policy' },
  { key: 'ZOTAC-RTX40', category: 'gpu', brand: 'ZOTAC', matchType: 'series', matchValue: 'GeForce RTX 40', warrantyType: 'months', baseMonths: 36, extensionMonths: 24, registrationRequired: true, priority: 60, sourceUrl: 'https://www.zotac.com/tw/page/product-warranty-policy' },
  { key: 'ZOTAC-RTX50', category: 'gpu', brand: 'ZOTAC', matchType: 'series', matchValue: 'GeForce RTX 50', warrantyType: 'months', baseMonths: 36, extensionMonths: 24, registrationRequired: true, priority: 60, sourceUrl: 'https://www.zotac.com/tw/page/product-warranty-policy' }
];

module.exports = { hardwareModels, brandAliases, warrantyRules, amdGpuPricingModels, intelCpuPricingModels };
