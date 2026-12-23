const axios = require('axios');

// PChome retired search v3.3 (every query answers 404 since 2026-12); v4.3 lists products under `Prods`.
async function scrape(keyword) {
  try {
    console.log(`[PChome] 正在透過 API 搜尋: ${keyword}`);
    const apiUrl = `https://ecshweb.pchome.com.tw/search/v4.3/all/results?q=${encodeURIComponent(keyword)}&page=1&pageCount=40`;
    const response = await axios.get(apiUrl, {
      headers: {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
        'Referer': 'https://24h.pchome.com.tw/',
        'Origin': 'https://24h.pchome.com.tw'
      },
      timeout: 5000
    });

    const results = [];
    const products = response.data.Prods || response.data.prods || [];
    products.forEach((item) => {
      const itemName = item.Name || item.name;
      const itemPrice = item.Price || item.price;
      const itemId = item.Id || item.id;
      results.push({
        platform: 'PChome',
        name: itemName || 'PChome 商品',
        price: itemPrice ? itemPrice.toLocaleString() : '請至官網確認',
        url: itemId
          ? `https://24h.pchome.com.tw/prod/${itemId}`
          : `https://24h.pchome.com.tw/search/?q=${encodeURIComponent(keyword)}`
      });
    });

    console.log(`[PChome] 搜尋完成，找到 ${results.length} 筆`);
    return results.slice(0, 99);
  } catch (error) {
    console.error(`PChome 爬蟲失敗: ${error.message}`);
    // Marked like the other stores' failures, so the market cache retries soon instead of keeping no PChome results.
    return [{ platform: 'PChome', name: '錯誤: 取得失敗 (API 異常)', price: 'N/A', url: 'https://24h.pchome.com.tw/' }];
  }
}

module.exports = { scrape };
