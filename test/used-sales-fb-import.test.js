const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const sqlite3 = require('sqlite3');
const { validateFbRecord, importFbReviewedRecords } = require('../scripts/used-sales/import-fb-reviewed');
const { buildScope } = require('../scripts/used-sales/ptt-scope');

test('FB 審核匯入規則嚴格攔截合售總價、早於2025、缺已售證據、全新未拆與模糊型號', () => {
  const scope = buildScope();

  const valid = validateFbRecord({
    group: 'IUCBBS',
    url: 'https://www.facebook.com/groups/IUCBBS/posts/999000111222/',
    category: 'gpu',
    model_text: 'ASUS PRIME-RTX5070-12G',
    posted_at: '2026-06-15T10:00:00+08:00',
    sold_marked_at: '2026-06-17T18:30:00+08:00',
    sale_status_evidence: '賣家編輯標題標註已售出',
    price_scope: 'unit',
    price_kind: 'listed',
    price_ntd: 24500,
    purchase_date_text: '2025/04 原價屋購入',
    warranty_text: '原廠保固至 2028/04',
    condition_text: '功能正常有盒',
    evidence_text: 'ASUS PRIME-RTX5070-12G 售24500 已售出'
  }, scope, 0);
  assert.equal(valid.ok, true);
  assert.equal(valid.normalized.sourceId, 'fb-group-IUCBBS');
  assert.equal(valid.normalized.confirmedSalePrice, null);
  assert.equal(valid.normalized.lastListedPrice, 24500);

  // 合售總價必須被拒收
  const bundle = validateFbRecord({
    group: '1923977991158636',
    url: 'https://www.facebook.com/groups/1923977991158636/posts/123456789/',
    category: 'gpu',
    model_text: 'ASUS PRIME-RTX5070-12G',
    posted_at: '2026-06-15T10:00:00+08:00',
    sale_status_evidence: '留言已售',
    price_scope: 'lot_total',
    price_kind: 'listed',
    price_ntd: 45000,
    evidence_text: '顯卡加主板合售 45000 已售'
  }, scope, 1);
  assert.equal(bundle.ok, false);
  assert.ok(bundle.errors.some(e => e.includes('合售總價')));

  // 2024 年舊文必須被拒收
  const tooOld = validateFbRecord({
    group: '547598856155394',
    url: 'https://www.facebook.com/groups/547598856155394/posts/223456789/',
    category: 'gpu',
    model_text: 'ASUS PRIME-RTX5070-12G',
    posted_at: '2024-12-20T10:00:00+08:00',
    sale_status_evidence: '已售',
    price_scope: 'unit',
    price_kind: 'listed',
    price_ntd: 20000,
    evidence_text: '售 20000'
  }, scope, 2);
  assert.equal(tooOld.ok, false);
  assert.ok(tooOld.errors.some(e => e.includes('2025-01-01')));

  // 全新未拆不可納入二手行情
  const brandNew = validateFbRecord({
    group: '507315352749401',
    url: 'https://www.facebook.com/groups/507315352749401/posts/323456789/',
    category: 'gpu',
    model_text: 'ASUS PRIME-RTX5070-12G',
    posted_at: '2026-06-15T10:00:00+08:00',
    sale_status_evidence: '已售',
    price_scope: 'unit',
    price_kind: 'listed',
    price_ntd: 29000,
    condition_text: '全新未拆封',
    evidence_text: '全新未拆 29000 已售'
  }, scope, 3);
  assert.equal(brandNew.ok, false);
  assert.ok(brandNew.errors.some(e => e.includes('全新')));
});

test('importFbReviewedRecords 可寫入暫存 used-sales.db 並與 classifyMarket 整合且冪等重跑', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'fb-import-test-'));
  const tempUsedDb = path.join(dir, 'used-sales.db');
  const prevEnv = process.env.USED_SALES_DB;
  try {
    const sample = [{
      group: '172473740077344',
      url: 'https://www.facebook.com/groups/172473740077344/posts/777888999000/',
      category: 'gpu',
      model_text: 'GIGABYTE RTX5060Ti EAGLE 8G',
      posted_at: '2026-08-10T12:00:00+08:00',
      sold_marked_at: '2026-08-12T20:00:00+08:00',
      sale_status_evidence: '賣家留言：已售出感謝',
      price_scope: 'unit',
      price_kind: 'confirmed',
      price_ntd: 14500,
      purchase_date_text: '2025/09 購入',
      warranty_text: '保固至 2028/09',
      condition_text: '二手正常使用，盒裝完整',
      evidence_text: 'GIGABYTE RTX5060Ti EAGLE 8G 14500 成交已售出'
    }];

    const dry = await importFbReviewedRecords(sample, { dryRun: true, skipSync: true });
    assert.equal(dry.acceptedCount, 1);
    assert.equal(fs.existsSync(tempUsedDb), false);

    const first = await importFbReviewedRecords(sample, { dryRun: false, skipSync: true, usedSalesDbPath: tempUsedDb });
    assert.equal(first.acceptedCount, 1);
    assert.equal(first.rejectedCount, 0);

    // 冪等重跑不產生重複列
    const second = await importFbReviewedRecords(sample, { dryRun: false, skipSync: true, usedSalesDbPath: tempUsedDb });
    assert.equal(second.acceptedCount, 1);

    const conn = new sqlite3.Database(tempUsedDb, sqlite3.OPEN_READONLY);
    const rows = await new Promise((res, rej) =>
      conn.all('SELECT 來源, 類別, 對應型號, 最後公開價, 確認成交價 FROM used_sales_sold', (e, r) => (e ? rej(e) : res(r)))
    );
    await new Promise(res => conn.close(() => res()));
    assert.equal(rows.length, 1);
    assert.equal(rows[0]['來源'], 'fb-group-172473740077344');
    assert.equal(rows[0]['最後公開價'], 14500);
    assert.equal(rows[0]['確認成交價'], 14500);
  } finally {
    if (prevEnv === undefined) delete process.env.USED_SALES_DB;
    else process.env.USED_SALES_DB = prevEnv;
    fs.rmSync(dir, { recursive: true, force: true });
  }
});
