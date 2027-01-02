const test = require('node:test');
const assert = require('node:assert/strict');
const { parsePttItems, pttSearchPlan, titleClosed, amount } = require('../src/services/ptt-listing');
const post = ({ title = '[賣/台北/面交] RTX 4060', name = 'RTX 4060', price = '7200', condition = '功能正常', replies = '' }) => parsePttItems(`<div id="main-content">
<div class="article-metaline"><span class="article-meta-tag">作者</span><span class="article-meta-value">seller (x)</span></div>
<div class="article-metaline"><span class="article-meta-tag">標題</span><span class="article-meta-value">${title}</span></div>
◎硬體型號: ${name}
◎欲售價格: ${price}
◎品樣狀況: ${condition}
◎交易方式: 面交
--
${replies}</div>`, title).map(item => [item.name, item.price]);
const reply = (text, author = 'seller') => `<div class="push"><span class="push-userid">${author}</span><span class="push-content">: ${text}</span></div>`;
const three = { title: '[賣/台北/皆可] 12400/B660/3060Ti', name: '1. i5-12400\n2. 華碩 B660M-A D4\n3. RTX 3060 Ti', price: '1. 3000\n2. 2000\n3. 6000' };

test('one article with several numbered products yields each product with its own price', () => {
  assert.deepEqual(post(three), [['i5-12400', 3000], ['華碩 B660M-A D4', 2000], ['RTX 3060 Ti', 6000]]);
  assert.deepEqual(post({ ...three, price: '1. 3000 (售出)\n2. 2000\n3. 6000 (售出' }), [['華碩 B660M-A D4', 2000]]);
  assert.deepEqual(post({ ...three, name: three.name.replace('i5-12400', 'i5-12400 (已售)') }).map(row => row[0]), ['華碩 B660M-A D4', 'RTX 3060 Ti']);
  assert.deepEqual(post({ ...three, name: three.name.replace('i5-12400', 'i5-12400 售出了') }).length, 2);
  assert.deepEqual(post({ ...three, name: three.name.replace('2. ', '').replace('3. ', '') }), []);
  assert.deepEqual(post({ ...three, replies: reply('1.3已售') }), [['華碩 B660M-A D4', 2000]]);
  assert.deepEqual(post({ ...three, replies: reply('已售出') }), []);
  assert.equal(post({ ...three, replies: reply('1已售', 'buyer') }).length, 3);
});
test('a set price is never given to one of its parts', () => {
  assert.deepEqual(post({ ...three, price: '1+2. 4500 不拆賣\n3. 6000' }), [['RTX 3060 Ti', 6000]]);
  assert.deepEqual(post({ ...three, price: '1. 3000\n2. 2000\n3. 6000\n1+2+3 打包 10000' }).length, 3);
  assert.deepEqual(post({ title: '[賣/台北/面交] 3400G 半套', name: 'AMD Ryzen 5 3400G\nB450M\nDDR4 8G*2', price: '4500' }), [['3400G 半套', 4500]]);
  assert.match(post({ ...three, name: '1. i5-12400\nB660M\nDDR4 16G\n2. 滑鼠', price: '1. 9000\n2. 300' })[0][0], /i5-12400 \/ B660M \/ DDR4/);
});
test('one total for several numbered parts is not the price of the first part', () => {
  assert.deepEqual(post({ ...three, price: '1. 12500' }), []);
  assert.deepEqual(post({ ...three, price: '1. 3000\n2+3. 7000' }), [['i5-12400', 3000]]);
});
test('the word 售出 in a reason or a rule is not a sold mark, and marks without a closing bracket are', () => {
  for (const condition of ['升級故售出', '換了新卡所以售出', '功能正常,售出後不退', '尚未售出']) assert.equal(post({ condition }).length, 1, condition);
  for (const condition of ['已售出', '全部售出', '已預訂', '已售出恕不回覆', '已確定售出 已售']) assert.equal(post({ condition }).length, 0, condition);
  for (const price of ['7200 (售出', '7200 (已預定)', '7200 售出', '(全數售出) 7200']) assert.equal(post({ price }).length, 0, price);
});
test('shipping notes do not hide the price, and unclear prices stay excluded', () => {
  for (const [text, value] of [['2,600元含運', 2600], ['1600+賣貨便運費38=1638', 1600], ['4300 (面交) 7-11 +60', 4300], ['面交4300,寄送4360', 4300],
    ['8500->8000', 8000], ['5000 (原價8900)', 5000], ['恕不議價 550', 550], ['12000 1y+退文', 12000]]) assert.equal(amount(text), value, text);
  for (const text of ['7,000 / 8,000', '賣貨便4800,面交4300', '26000(可議價)', '7200元起', '面議', '2.600', '']) assert.equal(amount(text), null, text);
});
test('a model search looks up the model number and keeps every spelling in titles', () => {
  for (const [keyword, query] of [['i5-12400', '12400'], ['R5 5600X', '5600'], ['RTX 4060 Ti', '4060'], ['Ultra 7 265K', '265'], ['DDR5 記憶體', 'DDR5 記憶體']]) assert.equal(pttSearchPlan(keyword).query, query);
  const { fits } = pttSearchPlan('i5-12400');
  for (const title of ['[賣/台北] I5 12400', '[賣/台北] 12400+B660', '[賣/台北] i5-12400F']) assert.ok(fits(title), title);
  assert.ok(!fits('[賣/台北] 112400'));
  assert.ok(titleClosed('[賣/台北] RTX 4060 (已售出)'));
  assert.ok(!titleClosed('[賣/台北] 12400(已售)/RTX 4060'));
});
