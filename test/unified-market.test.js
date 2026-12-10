const test = require('node:test');
const assert = require('node:assert/strict');
const axios = require('axios');
const { searchProductsWithMeta } = require('./helpers/market-search');
const { scrape } = require('../src/scrapers/ruten');

test('merged search routes Ruten once and combines, deduplicates and filters fixed prices', async () => {
  const retailCalls = [], usedCalls = [];
  const item = (name,price,url,extra={}) => ({name,price,url,platform:'露天',...extra});
  const result = await searchProductsWithMeta({ keyword:'RTX 4060', platforms:'ruten,ptt', exclude:'筆電' }, {
    getMarketData: async (query,platforms) => {
      retailCalls.push(platforms);
      return {products:[item('RTX 4060 顯示卡','9000','https://www.ruten.com.tw/item/show?1'),item('RTX 4060 顯示卡','1500~10000','https://www.ruten.com.tw/item/show?2')],meta:{updatedAt:1}};
    },
    searchUsedProducts: async options => {
      usedCalls.push(options.platforms);
      return {data:[item('二手 RTX 4060 顯示卡',7200,'https://www.ptt.cc/bbs/HardwareSale/M.1.A.001.html',{source:'ptt',condition:'used'}),item('二手 RTX 4060 顯示卡',7200,'https://www.ptt.cc/bbs/HardwareSale/M.1.A.001.html',{source:'ptt',condition:'used'})],meta:{updatedAt:2,sourceStatus:{ptt:{name:'PTT',status:'ok',count:2}}}};
    }
  });
  // Ruten is asked once per spelling (the second, 'RTX-4060', only feeds the price chart) and never as a used source.
  assert.deepEqual(retailCalls,[['ruten'],['ruten']]);
  assert.deepEqual(usedCalls,[['ptt'],['ptt']]);
  assert.deepEqual(result.data.map(item=>Number(item.price)),[7200,9000]);
  assert.equal(result.meta.mode,'unified');
  assert.equal(result.meta.sourceStatus.ptt.count,1);
});

test('one source group failing does not remove successful listings', async () => {
  const result=await searchProductsWithMeta({keyword:'RTX 4060',platforms:'ruten,ptt'}, {
    getMarketData:async()=>{throw new Error('offline');},
    searchUsedProducts:async()=>({data:[{name:'二手 RTX 4060 顯示卡',price:7000,platform:'PTT',source:'ptt',condition:'used',url:'https://www.ptt.cc/bbs/HardwareSale/M.1.A.001.html'}],meta:{sourceStatus:{}}})
  });
  assert.equal(result.data.length,1);
  assert.equal(result.meta.sourceStatus.retail.status,'unavailable');
});

test('original Ruten crawler rejects price ranges before picking the minimum', async () => {
  const original=axios.get;
  try {
    axios.get=async url=>url.includes('/search/')?{data:{Rows:[{Id:1},{Id:2},{Id:3}]}}:{data:[
      {ProdId:1,ProdName:'RTX 4060 顯示卡',PriceRange:[1500,10000]},
      {ProdId:2,ProdName:'RTX 4060 顯示卡',PriceRange:[7200,7200]},
      {ProdId:3,ProdName:'RTX 4060 顯示卡',Price:'1500~10000'}
    ]};
    const results=await scrape('RTX 4060');
    assert.equal(results.length,1);
    assert.equal(results[0].url,'https://www.ruten.com.tw/item/show?2');
  } finally {axios.get=original;}
});

test('the new / used switch narrows sources and listing condition', async () => {
  const item = (name, url, extra = {}) => ({ name, price: '9000', url, platform: '露天', ...extra });
  const retail = [
    item('RTX 4060 顯示卡', 'https://www.ruten.com.tw/item/show?1'),
    item('二手 RTX 4060 顯示卡 拆機', 'https://www.ruten.com.tw/item/show?2'),
    item('全新拆機 RTX 4060 顯示卡', 'https://www.ruten.com.tw/item/show?3'),
    item('RTX 4060 顯示卡', 'https://24h.pchome.com.tw/prod/A', { platform: 'PChome' }),
    item('福利品 RTX 4060 顯示卡', 'https://24h.pchome.com.tw/prod/B', { platform: 'PChome' })
  ];
  const used = { data: [item('二手 RTX 4060 顯示卡', 'https://www.ptt.cc/bbs/HardwareSale/M.1.A.001.html', { platform: 'PTT', source: 'ptt', condition: 'used' })],
    meta: { sourceStatus: { ptt: { name: 'PTT', status: 'ok', count: 1 } } } };
  const run = async condition => {
    const calls = { retail: [], used: [] };
    const result = await searchProductsWithMeta({ keyword: 'RTX 4060', platforms: 'ruten,pchome,ptt', condition }, {
      getMarketData: async (query, platforms) => { calls.retail.push(platforms); return { products: retail.filter(p => platforms.some(id => p.url.includes(id === 'pchome' ? 'pchome' : 'ruten'))), meta: {} }; },
      searchUsedProducts: async options => { calls.used.push(options.platforms); return used; }
    });
    return { calls, urls: result.data.map(p => p.url).sort(), condition: result.meta.condition };
  };
  const all = await run();
  assert.equal(all.urls.length, 6);
  assert.equal(all.condition, 'all');
  const fresh = await run('new');
  // Each spelling ('RTX4060', 'RTX-4060' for the price chart) asks the same sources.
  assert.deepEqual(fresh.calls, { retail: [['ruten', 'pchome'], ['ruten', 'pchome']], used: [] });
  assert.deepEqual(fresh.urls, ['https://24h.pchome.com.tw/prod/A', 'https://www.ruten.com.tw/item/show?1']);
  // 二手 also reads every store: retailers' 福利品 and '全新拆機' (both new and used words) are used listings.
  const second = await run('used');
  assert.deepEqual(second.calls, { retail: [['ruten', 'pchome'], ['ruten', 'pchome']], used: [['ptt'], ['ptt']] });
  assert.deepEqual(second.urls, ['https://24h.pchome.com.tw/prod/B', 'https://www.ptt.cc/bbs/HardwareSale/M.1.A.001.html',
    'https://www.ruten.com.tw/item/show?2', 'https://www.ruten.com.tw/item/show?3']);
  // Every listing lands in exactly one of 新品 and 二手.
  assert.deepEqual([...fresh.urls, ...second.urls].sort(), all.urls);
});

test('a precise model search queries both spellings and shows the same listings for either', async () => {
  const listing = (name, url) => ({ name, price: '5000', url, platform: '露天' });
  const byQuery = {
    'i5-12400': [listing('Intel Core i5-12400 盒裝處理器', 'https://www.ruten.com.tw/item/show?1')],
    i512400: [listing('i5-12400 CPU 二手 散片處理器', 'https://www.ruten.com.tw/item/show?2')]
  };
  const run = async (keyword, precise) => {
    const retailCalls = [], usedCalls = [];
    const result = await searchProductsWithMeta({ keyword, platforms: 'ruten,ptt,carousell', precise }, {
      getMarketData: async query => { retailCalls.push(query); return { products: byQuery[query] || [], meta: {} }; },
      searchUsedProducts: async options => { usedCalls.push([options.keyword, options.platforms]); return { data: [], meta: { sourceStatus: {} } }; }
    });
    return { retailCalls, usedCalls, urls: result.data.map(item => item.url).sort() };
  };
  const hyphen = await run('i5-12400', true), joined = await run('i5 12400', true);
  assert.deepEqual(hyphen.retailCalls, ['i5-12400', 'i512400']);
  assert.deepEqual(joined.retailCalls, ['i512400', 'i5-12400']);
  assert.deepEqual(hyphen.urls, joined.urls);
  assert.equal(hyphen.urls.length, 2);
  // Carousell opens a browser per search, so only the typed spelling goes there.
  assert.deepEqual(hyphen.usedCalls, [['i5-12400', ['ptt', 'carousell']], ['i512400', ['ptt']]]);
  // Without precise search the other spelling is still asked, but only for the price chart: the cards are the typed spelling's.
  const normal = await run('i5-12400', false);
  assert.deepEqual(normal.retailCalls, ['i5-12400', 'i512400']);
  assert.deepEqual(normal.urls, ['https://www.ruten.com.tw/item/show?1']);
});
