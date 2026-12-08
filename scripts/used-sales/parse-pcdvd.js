// Parser for PCDVD (vBulletin, Big5) used-market threads. Page structure is read here; the item and price rules
// are the shared forum rules in parse-coolaler.js (template fields, free-form lines, lots, sold notes).
const cheerio = require('cheerio');
const { parsePosts } = require('./parse-coolaler');

const PARSER_VERSION = 'pcdvd-rules-3';

function decode(buffer) {
  return new TextDecoder('big5').decode(buffer);
}

// '2026-09-24, 02:05 PM' (forum time, Taiwan) -> '2026-09-24T14:05:00+0800'
function postTime(text) {
  const match = text.match(/(20\d{2}-\d{2}-\d{2}),\s*(\d{1,2}):(\d{2})\s*([AP]M)/);
  if (!match) return null;
  let hour = Number(match[2]) % 12;
  if (match[4] === 'PM') hour += 12;
  return `${match[1]}T${String(hour).padStart(2, '0')}:${match[3]}:00+0800`;
}

function parseThread(html, { url, forumName }) {
  const $ = cheerio.load(html);
  const title = $('title').text().replace(/\s*-\s*PCDVD數位科技討論區\s*$/, '').trim();
  const posts = $('table.tborder').filter((_, node) => $(node).find('a.bigusername').length > 0).map((_, node) => {
    const table = $(node);
    // The message is the cell beside the author cell; rows alternate alt1/alt2, and quotes nest their own td.alt2.
    const body = table.find('a.bigusername').first().closest('td').next('td').clone();
    body.find('script, .smallfont, div[style*="margin-top"]').remove();
    return {
      author: table.find('a.bigusername').first().text().trim() || null,
      time: postTime(table.text()),
      // The post title repeats the thread title on the first line; the edit note is not seller text.
      // The signature block (after '__________________') describes the poster's own PC, not goods for sale;
      // bare image links are not item lines either.
      text: body.text().normalize('NFKC').replace(/\r/g, '').split(/_{10,}/)[0].replace(/此文章於.*?被.*?編輯\.?/g, '')
        .replace(/^\s*(?:\d+\s*[.、)]\s*)?https?:\/\/\S+\s*$/gm, '').replace(/\n\s*\n+/g, '\n').trim()
    };
  }).get();
  return parsePosts(title, posts, { url, forumName });
}

module.exports = { PARSER_VERSION, parseThread, decode, postTime };
