/* global document, getComputedStyle */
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
    await page.$eval('#market-condition button[data-condition="used"]', button => button.click());
    assert.deepEqual(await page.$$eval('#platform-checkboxes input:disabled', nodes => nodes.map(node => node.value)), ['sinya', 'pchome', 'momo', 'newegg', 'yahoo']);
    await page.click('.btn-search');
    await page.waitForSelector('.history-no-results');
    assert.equal(requests.at(-1).searchParams.get('condition'), 'used');
    assert.deepEqual(requests.at(-1).searchParams.get('platform').split(','), ['ruten', 'ptt', 'carousell', 'yahoo-auction']);
    await page.$eval('#market-condition button[data-condition="all"]', button => button.click());
    await page.click('.btn-search');
    await page.waitForFunction(() => document.querySelector('#loading').style.display === 'none');
    assert.equal(requests.at(-1).searchParams.has('condition'), false);
    assert.equal(requests.at(-1).searchParams.get('platform').split(',').length, 9);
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
    assert.deepEqual(errors, []);
  } finally {
    await browser.close();
  }
});
