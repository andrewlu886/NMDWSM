const test = require('node:test');
const assert = require('node:assert/strict');
const { parsePosts } = require('../scripts/used-sales/parse-coolaler');
const { parseThread } = require('../scripts/used-sales/parse-pcdvd');

function lastPrice(reply) {
  const posts = [{ author: 'seller', time: 't0', text: '1.品名 : AMD Ryzen 7 9800X3D\n4.售價 : 14000' }, { author: 'seller', time: 't1', text: reply }];
  return parsePosts('售 9800X3D', posts, { url: 'u', forumName: null }).items[0].last_listed_price;
}

test('a seller bump that restates the asking price becomes the last listed price', () => {
  assert.equal(lastPrice('-200推一下 賣5100元'), 5100);
  assert.equal(lastPrice('-1000推一下 賣1萬元'), 10000);
  assert.equal(lastPrice('售價調整 售:2500元 7-11店到店加60元'), 2500);
});

test('model numbers, bundle offers and shop links are not a restated price', () => {
  assert.equal(lastPrice('改售9850X3D 3Q!!'), 14000);
  assert.equal(lastPrice('和賣記憶体96GB合購全收售11000'), 14000);
  assert.equal(lastPrice('另加賣一片技嘉2060 6G顯卡 售3000元'), 14000);
  assert.equal(lastPrice('賣貨便下單 https://myship.7-11.com.tw/x'), 14000);
});

test('PCDVD reads posts in both alternating row styles', () => {
  const post = (cls, author, time, text) => `<table class="tborder"><tr valign="top"><td class="${cls}"><a class="bigusername">${author}</a>
    <div class="smallfont">加入日期: Apr 2005</div></td><td class="${cls}"><div>${text}</div></td></tr>
    <tr><td><div class="smallfont">${time} #1</div></td><td></td></tr></table>`;
  const html = `<title>[高雄售]第13代I5 13600K處理器 - PCDVD數位科技討論區</title>${
    post('alt2', 'metom', '2025-07-14, 03:10 PM', '第13代I5 13600K處理器<br>高雄面交需自取5300元')}${
    post('alt1', 'metom', '2025-07-16, 10:48 AM', '-200推一下<br>賣5100元')}`;
  const parsed = parseThread(html, { url: 'u', forumName: '電腦核心零組件' });
  assert.equal(parsed.post_count, 2);
  assert.deepEqual(parsed.events.map(event => [event.event_kind, event.amount]), [['listed', null], ['price_drop', 5100]]);
  assert.equal(parsed.items[0].last_listed_price, 5100);
});
