/* global document, getComputedStyle, window, DOMMatrix */
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const puppeteer = require('puppeteer');
const publicDir = path.resolve(__dirname, '../public');
const html = fs.readFileSync(path.join(publicDir, 'scrape.html'), 'utf8');

test('market page inline scripts compile before browser interaction', () => {
  for (const match of html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) {
    if (match[1].trim()) new vm.Script(match[1], { filename: 'scrape.html' });
  }
});

test('market page button, Enter, URL keyword, results, history and failures work in a browser', async () => {
  const browser = await puppeteer.launch({ headless: true, pipe: true, timeout: 15000 });
  try {
    const page = await browser.newPage();
    const errors = [];
    const requests = [];
    page.on('pageerror', error => errors.push(error.message));
    let status = 200;
    let result = { success: true, data: [{
      name: 'RTX 5080 顯示卡', platform: 'PChome', price: '40,000',
      url: 'https://24h.pchome.com.tw/prod/TEST'
    }], meta: { updatedAt: 1800000000000 } };
    await page.setRequestInterception(true);
    page.on('request', request => {
      const url = new URL(request.url());
      let contentType = 'text/plain';
      let body = '';
      let responseStatus = 200;
      if (url.pathname === '/api/scrape') {
        requests.push(url);
        contentType = 'application/json';
        body = JSON.stringify(result);
        responseStatus = status;
      } else if (url.pathname === '/scrape') {
        contentType = 'text/html';
        body = html;
      } else if (url.hostname === 'localhost' && /^\/(?:history-store\.js|market-search-policy\.js|style\.css|site-theme\.css|history\.css|market-page\.css|market-history\.(?:js|css))$/.test(url.pathname)) {
        contentType = url.pathname.endsWith('.js') ? 'application/javascript' : 'text/css';
        body = fs.readFileSync(path.join(publicDir, url.pathname.slice(1)), 'utf8');
      }
      request.respond({ status: responseStatus, contentType, body }).catch(() => {});
    });
    await page.goto('http://localhost:3999/scrape');
    assert.equal(await page.$('.market-mode-tabs'), null);
    assert.equal(await page.$('input[value="facebook"]'), null);
    assert.equal(await page.$$eval('input[type="checkbox"][value="ruten"]', nodes => nodes.length), 1);
    assert.equal(await page.$eval('#platform-checkboxes input[value="ptt"]', node => getComputedStyle(node).accentColor), 'rgb(47, 159, 224)');
    await page.type('#keyword-input', 'rtx 5080');
    await page.click('.btn-search');
    await page.waitForSelector('.result-card');
    assert.equal(requests[0].searchParams.get('keyword'), 'rtx 5080');
    assert.equal(requests[0].searchParams.has('mode'), false);
    assert.equal(requests[0].searchParams.get('platform').split(',').length, 9);
    assert.ok(requests[0].searchParams.get('platform').split(',').includes('mobile01'));
    assert.match(await page.$eval('.result-card', node => node.textContent), /RTX 5080.*NT\$ 40,000/);
    await page.waitForSelector('.history-entry');
    await page.$$eval('.history-actions button', buttons => buttons.find(button => button.textContent === '查看結果').click());
    assert.equal(await page.$('#results-container a'), null);
    assert.match(await page.$eval('#results-container', node => node.textContent), /40,000/);
    // Enter also submits, with precision exclusions carried to the backend.
    await page.click('#precision-toggle');
    await page.focus('#keyword-input');
    await page.keyboard.press('Enter');
    await page.waitForFunction(() => document.querySelector('.market-data-freshness'));
    assert.equal(requests.length, 2);
    assert.match(requests[1].searchParams.get('exclude'), /筆電|筆記型電腦/);
    // Agent links automatically fill the keyword and initiate a search.
    await page.goto('http://localhost:3999/scrape?keyword=RTX%205080');
    await page.waitForSelector('.result-card');
    assert.equal(await page.$eval('#keyword-input', node => node.value), 'RTX 5080');
    assert.equal(requests.length, 3);
    result = { success: true, data: [] };
    await page.click('.btn-search');
    await page.waitForSelector('.history-no-results');
    assert.match(await page.$eval('#results-container', node => node.textContent), /沒有找到相關結果/);
    status = 429;
    result = { success: false, message: '查詢過於頻繁，請稍後再試。' };
    await page.click('.btn-search');
    await page.waitForSelector('.history-search-error');
    assert.match(await page.$eval('.history-search-error', node => node.textContent), /查詢過於頻繁/);
    assert.equal(await page.$eval('#loading', node => getComputedStyle(node).display), 'none');
    // The new / used switch limits the requested sources and passes the condition; switching back restores them.
    status = 200;
    result = { success: true, data: [] };
    // 新品 greys out the used-only sources; 二手 greys out the new-only stores and keeps 露天 and the used sources.
    await page.$eval('#market-condition button[data-condition="new"]', button => button.click());
    assert.deepEqual(await page.$$eval('#platform-checkboxes input:disabled', nodes => nodes.map(node => node.value)), ['ptt', 'carousell', 'yahoo-auction', 'mobile01']);
    await page.click('.btn-search');
    await page.waitForSelector('.history-no-results');
    assert.equal(requests.at(-1).searchParams.get('condition'), 'new');
    assert.equal(requests.at(-1).searchParams.get('platform').split(',').length, 5);
    await page.$eval('#market-condition button[data-condition="used"]', button => button.click());
    assert.deepEqual(await page.$$eval('#platform-checkboxes input:disabled', nodes => nodes.map(node => node.value)), ['sinya', 'pchome', 'momo', 'yahoo']);
    await page.click('.btn-search');
    await page.waitForSelector('.history-no-results');
    assert.equal(requests.at(-1).searchParams.get('condition'), 'used');
    assert.equal(requests.at(-1).searchParams.get('platform'), 'ruten,ptt,carousell,yahoo-auction,mobile01');
    await page.$eval('#market-condition button[data-condition="all"]', button => button.click());
    await page.click('.btn-search');
    await page.waitForFunction(() => document.querySelector('#loading').style.display === 'none');
    assert.equal(requests.at(-1).searchParams.has('condition'), false);
    assert.equal(requests.at(-1).searchParams.get('platform').split(',').length, 9);
    // Listings hidden by the price check sit in a collapsed section that names the reference price.
    result = { success: true, data: [{ name: 'RTX 5090 32G 顯示卡', platform: 'PChome', price: '99990', url: 'https://24h.pchome.com.tw/prod/A' }],
      meta: { priceReference: { newPrice: 99990, usedPrice: null }, priceOutliers: [
        { name: 'RTX 5090 32G 三風扇顯卡', platform: '露天', price: '870', url: 'https://www.ruten.com.tw/item/show?1', priceCheck: 'low' }] } };
    await page.click('.btn-search');
    await page.waitForSelector('details.price-outliers');
    assert.match(await page.$eval('details.price-outliers summary', node => node.textContent), /已隱藏 1 筆價格遠低於行情的商品（參考價：新品 NT\$ 99,990）/);
    assert.match(await page.$eval('details.price-outliers .result-card', node => node.textContent), /遠低於參考價/);
    assert.equal(await page.$$eval('#results-container > .result-card', nodes => nodes.length), 1);
    // Pressing and dragging the thumb selects whichever option it is released over.
    const centers = await page.$eval('#market-condition', group => {
      group.scrollIntoView({ block: 'center' });
      return [...group.querySelectorAll('button')].map(button => {
        const box = button.getBoundingClientRect();
        return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
      });
    });
    const condition = () => page.$eval('#market-condition', group => group.dataset.condition);
    await page.mouse.move(centers[0].x, centers[0].y);
    await page.mouse.down();
    await page.mouse.move(centers[2].x, centers[2].y, { steps: 8 });
    assert.equal(await condition(), 'used', 'the option changes while dragging');
    await page.mouse.move(centers[1].x, centers[1].y, { steps: 4 });
    await page.mouse.up();
    assert.equal(await condition(), 'new');
    assert.equal(await page.$eval('.market-condition-thumb', thumb => thumb.style.transform), '', 'released thumb returns to its slot');
    // Precise search only opens for keywords it has rules for; other keywords freeze the switch off.
    const typeKeyword = value => page.$eval('#keyword-input', (input, text) => {
      input.value = text;
      input.dispatchEvent(new Event('input'));
    }, value);
    await page.$eval('#precision-toggle', toggle => { if (!toggle.checked) toggle.click(); });
    await typeKeyword('電競椅');
    assert.deepEqual(await page.$eval('#precision-toggle', toggle => [toggle.disabled, toggle.checked]), [true, false]);
    assert.equal(await page.$eval('#precision-hint', hint => hint.hidden), false);
    assert.equal(await page.$eval('#exclude-input', input => input.value), '');
    await typeKeyword('DDR5 32G');
    assert.equal(await page.$eval('#precision-toggle', toggle => toggle.disabled), false);
    await page.$eval('#precision-toggle', toggle => toggle.click());
    assert.equal(await page.$eval('#exclude-input', input => input.value), '伺服器 ECC 組合');
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test('market history snapshots re-judge 露天 listings with the current rules', async () => {
  const { rutenCondition } = require('../src/services/computer-product');
  const browser = await puppeteer.launch({ headless: true, pipe: true, timeout: 15000 });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.setRequestInterception(true);
    page.on('request', request => {
      const url = new URL(request.url());
      let contentType = 'text/plain';
      let body = '';
      if (url.pathname === '/api/ruten-condition') {
        contentType = 'application/json';
        body = JSON.stringify({ success: true, conditions: JSON.parse(request.postData()).names.map(name => rutenCondition({ name })) });
      } else if (url.pathname === '/scrape') {
        contentType = 'text/html';
        body = html;
      } else if (url.hostname === 'localhost' && /^\/(?:history-store\.js|market-search-policy\.js|style\.css|site-theme\.css|history\.css|market-page\.css|market-history\.(?:js|css))$/.test(url.pathname)) {
        contentType = url.pathname.endsWith('.js') ? 'application/javascript' : 'text/css';
        body = fs.readFileSync(path.join(publicDir, url.pathname.slice(1)), 'utf8');
      }
      request.respond({ status: 200, contentType, body }).catch(() => {});
    });
    await page.goto('http://localhost:3999/scrape');
    const old = { name: 'Lenovo T480s / i5-8250U / 8G / 256G SSD/ 14吋 文書筆電', platform: '露天', price: '3,200', url: 'https://www.ruten.com.tw/item/show?1' };
    const fresh = { name: 'ASUS Vivobook 15 i5-1235U/16G/512G 文書筆電', platform: '露天', price: '18,000', url: 'https://www.ruten.com.tw/item/show?2' };
    const mixed = { name: '【戰66高性能輕薄筆電】筆記型電腦 惠普戰66七代/六代酷睿版 高性能Ultra5辦公輕薄便攜設計', platform: '露天', price: '40,474', url: 'https://www.ruten.com.tw/item/show?3' };
    const store = { name: 'ASUS Vivobook 15 文書筆電', platform: 'PChome', price: '20,000', url: 'https://24h.pchome.com.tw/prod/A' };
    // Old snapshots were judged by the rules of their day; viewing one asks the server to judge 露天 again.
    const view = async condition => {
      const id = await page.evaluate((condition, results) => window.NMDHistory.add('marketSearches', {
        criteria: { keyword: '文書筆電', exclude: '', platforms: ['ruten', 'pchome'], precise: false, autoExcludeWords: [], mode: 'unified', condition },
        results }), condition, [old, fresh, mixed, store]);
      await page.goto(`http://localhost:3999/scrape?history=${id}&historyAction=view`);
      await page.waitForSelector('.result-card h4');
      return page.$$eval('.result-card h4', nodes => nodes.map(node => node.textContent));
    };
    assert.deepEqual(await view('all'), [old.name, fresh.name, store.name]);
    assert.deepEqual(await view('new'), [fresh.name, store.name]);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test('the price chart draws only precise single-part listings, live and from history, with a spaced legend', async () => {
  const { marketChartFlags } = require('../src/services/search');
  const browser = await puppeteer.launch({ headless: true, pipe: true, timeout: 15000 });
  try {
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const shop = (name, price, platform = 'PChome') => ({ name, price: String(price), platform, url: `https://24h.pchome.com.tw/prod/${encodeURIComponent(name)}` });
    const box = shop('Intel Core i5-14400 盒裝', 6290), tray = shop('Intel i5-14400 盒裝處理器', 6390, 'Yahoo購物');
    const neighbour = shop('Intel i5-14400F 盒裝', 5290), pc = shop('i5-14400 桌機 16G/512G', 18900, 'Momo');
    let result = { success: true, data: [], meta: {} };
    let chartApi = 'ok';
    await page.setRequestInterception(true);
    page.on('request', request => {
      const url = new URL(request.url());
      let contentType = 'text/plain', body = '', status = 200;
      if (url.hostname === 'cdn.jsdelivr.net' && url.pathname.includes('echarts')) {
        // A stand-in for ECharts that records every option the page draws.
        contentType = 'application/javascript';
        body = 'window.__charts=[];window.echarts={init:()=>({setOption(o){window.__charts.push(o)},clear(){},resize(){},on(){}})};';
      } else if (url.pathname === '/api/scrape') {
        contentType = 'application/json'; body = JSON.stringify(result);
      } else if (url.pathname === '/api/market-chart') {
        contentType = 'application/json';
        const payload = JSON.parse(request.postData());
        if (chartApi === 'down') status = 500;
        body = JSON.stringify({ success: chartApi !== 'down', ...marketChartFlags(payload.items, payload) });
      } else if (url.pathname === '/api/ruten-condition') {
        contentType = 'application/json'; body = JSON.stringify({ success: true, conditions: [] });
      } else if (url.pathname === '/scrape') {
        contentType = 'text/html'; body = html;
      } else if (url.hostname === 'localhost' && /^\/(?:history-store\.js|market-search-policy\.js|style\.css|site-theme\.css|history\.css|market-page\.css|market-history\.(?:js|css))$/.test(url.pathname)) {
        contentType = url.pathname.endsWith('.js') ? 'application/javascript' : 'text/css';
        body = fs.readFileSync(path.join(publicDir, url.pathname.slice(1)), 'utf8');
      }
      request.respond({ status, contentType, body }).catch(() => {});
    });
    await page.goto('http://localhost:3999/scrape');
    const plotted = () => page.evaluate(() => {
      const option = window.__charts.at(-1);
      return option.series.filter(series => series.type === 'scatter').flatMap(series => series.data.map(point => point.meta.name)).sort();
    });
    const panelHidden = () => page.$eval('#scrape-chart-panel', node => node.hidden);
    const searchFor = async (keyword, data, chartTarget, listings = []) => {
      result = { success: true, data, meta: { chart: { target: chartTarget, listings } } };
      await page.$eval('#keyword-input', (node, value) => { node.value = value; }, keyword);
      await page.click('.btn-search');
      await page.waitForFunction(() => document.querySelector('#loading').style.display === 'none');
    };

    // Live: the cards keep every result; the chart takes only the listings the server marked.
    await searchFor('i5-14400', [{ ...box, chartEligible: true }, { ...tray, chartEligible: true }, neighbour, pc], 'part_cpu');
    assert.equal(await page.$$eval('.result-card', nodes => nodes.length), 4);
    assert.equal(await panelHidden(), false);
    assert.deepEqual(await plotted(), [box.name, tray.name].sort());
    const legend = await page.evaluate(() => { const option = window.__charts.at(-1); return { gap: option.legend.itemGap, bottom: option.grid.bottom, nameGap: option.xAxis.nameGap }; });
    assert.ok(legend.gap >= 24 && legend.bottom - legend.nameGap >= 40, JSON.stringify(legend));

    // A normal search's other spelling ('i514400') joins the chart only; it is kept with the history snapshot too.
    const spelled = { ...shop('Intel i514400 盒裝 處理器', 6490, 'Momo'), chartEligible: true };
    await searchFor('i5-14400', [{ ...box, chartEligible: true }, neighbour], 'part_cpu', [spelled]);
    assert.deepEqual(await page.$$eval('.result-card h4, .result-card .result-title', nodes => nodes.length), 2);
    assert.deepEqual(await plotted(), [box.name, spelled.name].sort());
    const saved = await page.evaluate(async () => (await window.NMDHistory.list('marketSearches'))[0]);
    assert.deepEqual(saved.chartListings.map(item => item.name), [spelled.name]);
    const judged = page.waitForResponse(response => response.url().includes('/api/market-chart'));
    await page.goto(`http://localhost:3999/scrape?history=${saved.id}&historyAction=view`);
    await page.waitForSelector('.result-card');
    await judged;
    await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 50)));
    assert.equal(await page.$$eval('.result-card', nodes => nodes.length), 2);
    assert.deepEqual(await plotted(), [box.name, spelled.name].sort());
    // No cards but chart listings: the chart still matches the precise one.
    await searchFor('i5-14400', [], 'part_cpu', [spelled]);
    assert.equal(await panelHidden(), false);
    assert.deepEqual(await plotted(), [spelled.name]);

    // A named part with nothing to count says so where the chart would be.
    const emptyNotice = () => page.$eval('#scrape-chart-empty', node => node.hidden ? '' : node.textContent);
    const f = shop('Intel i9-12900F ES 正顯版 拆機', 11340, '露天'), laptop = shop('ASUS ROG Strix 15.6吋筆電 (i9-12900H/RTX 3060)', 27500);
    await searchFor('i9-12900', [f, laptop], 'part_cpu');
    assert.equal(await page.$$eval('.result-card', nodes => nodes.length), 2);
    assert.equal(await panelHidden(), true);
    assert.equal(await emptyNotice(), '當前無「i9-12900」單品可供統計，暫不顯示價格圖表。');

    // A category word marks nothing: no chart, no notice, and the previous one is not kept.
    await searchFor('CPU', [box, neighbour], null);
    assert.equal(await page.$$eval('.result-card', nodes => nodes.length), 2);
    assert.equal(await panelHidden(), true);
    assert.equal(await emptyNotice(), '');

    // History asks the server to judge the saved listings again; without an answer it draws nothing.
    const save = keyword => page.evaluate((keyword, results) => window.NMDHistory.add('marketSearches', {
      criteria: { keyword, exclude: '', platforms: ['pchome', 'momo', 'yahoo'], precise: false, autoExcludeWords: [], mode: 'unified', condition: 'all' },
      results }), keyword, [{ ...box, chartEligible: true }, { ...neighbour, chartEligible: true }, { ...pc, chartEligible: true }, tray]);
    const view = async id => {
      // Cards show at once; the chart waits for the server's judgement of the saved listings.
      const judged = page.waitForResponse(response => response.url().includes('/api/market-chart'));
      await page.goto(`http://localhost:3999/scrape?history=${id}&historyAction=view`);
      await page.waitForSelector('.result-card');
      await judged;
      await page.evaluate(() => new Promise(resolve => setTimeout(resolve, 50)));
    };
    await view(await save('i5-14400'));
    assert.equal(await page.$$eval('.result-card', nodes => nodes.length), 4);
    assert.deepEqual(await plotted(), [box.name, tray.name].sort());
    await view(await save('CPU'));
    assert.equal(await panelHidden(), true);
    assert.equal(await emptyNotice(), '');
    // A saved 二手 search of a named part with nothing to count shows the same notice, naming the view.
    await view(await page.evaluate(results => window.NMDHistory.add('marketSearches', {
      criteria: { keyword: 'i9-12900', exclude: '', platforms: ['ruten', 'yahoo-auction'], precise: false, autoExcludeWords: [], mode: 'unified', condition: 'used' },
      results }), [f, laptop]));
    assert.equal(await panelHidden(), true);
    assert.equal(await emptyNotice(), '當前無「i9-12900」二手單品可供統計，暫不顯示價格圖表。');
    chartApi = 'down';
    await view(await save('i5-14400'));
    assert.equal(await panelHidden(), true);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});

test('the 全部／新品／二手 switch searches again where it settles, and drags with some resistance', async () => {
  const browser = await puppeteer.launch({ headless: true, pipe: true, timeout: 15000 });
  try {
    const page = await browser.newPage();
    await page.setViewport({ width: 1280, height: 900 });
    const errors = [], requests = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.setRequestInterception(true);
    page.on('request', request => {
      const url = new URL(request.url());
      let contentType = 'text/plain', body = '';
      if (url.pathname === '/api/scrape') {
        requests.push(url.searchParams.get('condition') || 'all');
        contentType = 'application/json';
        body = JSON.stringify({ success: true, data: [{ name: 'RTX 4060 顯示卡', platform: 'PChome', price: '9000', url: 'https://24h.pchome.com.tw/prod/A' }], meta: {} });
      } else if (url.pathname === '/scrape') {
        contentType = 'text/html'; body = html;
      } else if (url.hostname === 'localhost' && /^\/(?:history-store\.js|market-search-policy\.js|style\.css|site-theme\.css|history\.css|market-page\.css|market-history\.(?:js|css))$/.test(url.pathname)) {
        contentType = url.pathname.endsWith('.js') ? 'application/javascript' : 'text/css';
        body = fs.readFileSync(path.join(publicDir, url.pathname.slice(1)), 'utf8');
      }
      request.respond({ status: 200, contentType, body }).catch(() => {});
    });
    await page.goto('http://localhost:3999/scrape');
    const settle = () => page.evaluate(() => new Promise(resolve => setTimeout(resolve, 500)));
    const condition = () => page.$eval('#market-condition', node => node.dataset.condition);

    // Without a keyword the switch only changes the sources, as before.
    await page.click('#market-condition button[data-condition="new"]');
    await settle();
    assert.deepEqual(requests, []);
    await page.click('#market-condition button[data-condition="all"]');
    // The switch searches 300 ms after it settles; typing before that would add a second search.
    await settle();
    await page.type('#keyword-input', 'rtx 4060');
    await page.click('.btn-search');
    await page.waitForSelector('.result-card');
    assert.deepEqual(requests, ['all']);

    // A click searches the chosen view; clicking the view already shown does not search again.
    await page.click('#market-condition button[data-condition="new"]');
    await settle();
    assert.deepEqual(requests, ['all', 'new']);
    await page.click('#market-condition button[data-condition="new"]');
    await settle();
    assert.deepEqual(requests, ['all', 'new']);

    // Arrow keys pressed in a row search once, where they stop.
    await page.focus('#market-condition button[aria-checked="true"]');
    await page.keyboard.press('ArrowRight');
    await page.keyboard.press('ArrowRight');
    await settle();
    assert.equal(await condition(), 'all');
    assert.deepEqual(requests, ['all', 'new', 'all']);

    // Dragging: the thumb lags behind the pointer near a slot, nothing is searched mid-drag, and the release searches once.
    const thumb = await page.$eval('.market-condition-thumb', node => { const box = node.getBoundingClientRect(); return { x: box.left + box.width / 2, y: box.top + box.height / 2, width: box.width }; });
    await page.mouse.move(thumb.x, thumb.y);
    await page.mouse.down();
    await page.mouse.move(thumb.x + 10, thumb.y);
    await page.mouse.move(thumb.x + thumb.width * 0.25, thumb.y);
    const lag = await page.$eval('.market-condition-thumb', node => new DOMMatrix(getComputedStyle(node).transform).m41);
    assert.ok(lag < thumb.width * 0.25 * 0.5, `thumb moved ${lag}px for a ${thumb.width * 0.25}px drag`);
    assert.equal(await condition(), 'all');
    await page.mouse.move(thumb.x + thumb.width * 2, thumb.y, { steps: 8 });
    assert.equal(await condition(), 'used');
    await settle();
    assert.deepEqual(requests, ['all', 'new', 'all'], 'no search while the pointer is still down');
    await page.mouse.up();
    await settle();
    assert.deepEqual(requests, ['all', 'new', 'all', 'used']);

    // Opening a saved search restores its view without searching.
    const id = await page.evaluate(() => window.NMDHistory.add('marketSearches', {
      criteria: { keyword: 'rtx 4060', exclude: '', platforms: ['pchome'], precise: false, autoExcludeWords: [], mode: 'unified', condition: 'new' },
      results: [{ name: 'RTX 4060 顯示卡', platform: 'PChome', price: '9000', url: 'https://24h.pchome.com.tw/prod/A' }] }));
    await page.goto(`http://localhost:3999/scrape?history=${id}&historyAction=view`);
    await page.waitForSelector('.result-card');
    await settle();
    assert.equal(await condition(), 'new');
    assert.deepEqual(requests, ['all', 'new', 'all', 'used']);
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
