/* eslint-env browser */
// 市價查詢歷史紀錄抽屜：每個頁面共用。泡泡按鈕開關，點清單外或按 Esc 也會收回；開啟時清單外無法操作。
// 市價查詢頁用 setHandlers 直接在頁面內查看或重新查詢；其他頁面則帶著紀錄編號前往市價查詢頁。
(function () {
  const STORE = 'marketSearches';
  const root = document.documentElement;

  document.body.insertAdjacentHTML('beforeend', `
    <button type="button" class="market-history-bubble" id="market-history-toggle" aria-expanded="false" aria-controls="market-history-drawer" aria-label="開啟市價查詢歷史紀錄">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4.5h4.5"/><path d="M12 7.5V12l3 2"/></svg>
    </button>
    <div class="market-history-backdrop" id="market-history-backdrop"></div>
    <aside class="market-history-drawer" id="market-history-drawer" aria-labelledby="market-history-title" tabindex="-1" inert>
      <div class="market-history-head">
        <h2 id="market-history-title">市價查詢歷史紀錄</h2>
        <p>只存在這個瀏覽器，最多 20 筆。二手來源不保存商品快照，請重新查詢。</p>
      </div>
      <p class="market-history-status" id="market-history-status" role="status" aria-live="polite"></p>
      <div class="market-history-list" id="market-history-list"></div>
      <div class="market-history-foot">
        <button type="button" id="market-history-clear" hidden>清除全部</button>
      </div>
    </aside>`);

  const toggle = document.getElementById('market-history-toggle');
  const drawer = document.getElementById('market-history-drawer');
  const backdrop = document.getElementById('market-history-backdrop');
  const list = document.getElementById('market-history-list');
  const status = document.getElementById('market-history-status');
  const clear = document.getElementById('market-history-clear');
  const openMarketPage = action => record => {
    window.location.href = `/scrape?history=${encodeURIComponent(record.id)}&historyAction=${action}`;
  };
  let handlers = { view: openMarketPage('view'), requery: openMarketPage('requery') };

  function shortDate(value) {
    const date = new Date(value);
    const pad = number => String(number).padStart(2, '0');
    return `${date.getFullYear()}/${pad(date.getMonth() + 1)}/${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  function syncHeaderOffset() {
    const header = document.querySelector('body > header');
    const logo = header && header.querySelector('.logo');
    root.style.setProperty('--market-header-bottom', `${header ? header.offsetHeight : 0}px`);
    // 泡泡按鈕與 logo 垂直置中對齊；導覽列固定在頂端，所以只需相對 header 計算。
    // logo 靠到左邊、放不下泡泡時（或頁面沒有 logo），泡泡改浮在左下角。
    if (!logo) {
      root.classList.add('market-bubble-floating');
      return;
    }
    const logoBox = logo.getBoundingClientRect();
    root.classList.toggle('market-bubble-floating', logoBox.left < toggle.offsetWidth + 40);
    const top = logoBox.top - header.getBoundingClientRect().top + logoBox.height / 2 - toggle.offsetHeight / 2;
    root.style.setProperty('--market-bubble-top', `${Math.round(top)}px`);
  }

  function setOpen(open) {
    if (open) syncHeaderOffset();
    root.classList.toggle('market-history-open', open);
    drawer.inert = !open;
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? '收回市價查詢歷史紀錄' : '開啟市價查詢歷史紀錄');
    if (open) drawer.focus({ preventScroll: true });
  }

  async function refresh() {
    try {
      const records = await window.NMDHistory.list(STORE);
      list.replaceChildren();
      clear.hidden = records.length === 0;
      if (!records.length) {
        status.textContent = '目前沒有市價查詢紀錄，搜尋後會自動保存在這裡。';
        return;
      }
      status.textContent = '';
      records.forEach(record => {
        const entry = document.createElement('article');
        entry.className = 'history-entry';
        const summary = document.createElement('div');
        summary.className = 'market-history-summary';
        const title = document.createElement('strong');
        title.textContent = record.criteria.keyword;
        const meta = document.createElement('span');
        meta.className = 'market-history-meta';
        meta.textContent = `${shortDate(record.createdAt)} · ${record.criteria.mode === 'used' ? '二手查詢' : `${record.results.length} 筆${record.criteria.condition === 'new' ? '新品' : '商品'}`} · ${record.criteria.platforms.length} 個通路`;
        meta.title = record.criteria.platforms.join('、');
        summary.append(title, meta);
        if (record.criteria.exclude) {
          const exclude = document.createElement('span');
          exclude.className = 'market-history-exclude';
          exclude.textContent = `排除：${record.criteria.exclude}`;
          summary.appendChild(exclude);
        }
        const actions = document.createElement('div');
        actions.className = 'history-actions';
        for (const [label, action] of [
          ['查看結果', () => { setOpen(false); handlers.view(record); }],
          ['重新查詢', () => { setOpen(false); handlers.requery(record); }],
          ['刪除', async () => {
            try {
              await window.NMDHistory.remove(STORE, record.id);
              await refresh();
            } catch (_) {
              status.textContent = '刪除紀錄失敗，請稍後再試。';
            }
          }]
        ].filter(([label]) => label !== '查看結果' || record.criteria.mode !== 'used')) {
          const button = document.createElement('button');
          button.type = 'button';
          if (label === '刪除') button.className = 'is-danger';
          button.textContent = label;
          button.addEventListener('click', action);
          actions.appendChild(button);
        }
        entry.append(summary, actions);
        list.appendChild(entry);
      });
    } catch (_) {
      status.textContent = '此瀏覽器目前無法使用歷史紀錄，市價查詢仍可正常使用。';
    }
  }

  async function find(id) {
    const records = await window.NMDHistory.list(STORE);
    return records.find(record => String(record.id) === String(id)) || null;
  }

  toggle.addEventListener('click', () => setOpen(!root.classList.contains('market-history-open')));
  backdrop.addEventListener('click', () => setOpen(false));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && root.classList.contains('market-history-open')) {
      setOpen(false);
      toggle.focus();
    }
  });
  clear.addEventListener('click', async () => {
    if (!window.confirm('確定要清除所有市價查詢歷史紀錄嗎？')) return;
    try {
      await window.NMDHistory.clear(STORE);
      await refresh();
    } catch (_) {
      status.textContent = '清除紀錄失敗，請稍後再試。';
    }
  });
  window.addEventListener('resize', syncHeaderOffset);
  window.addEventListener('load', syncHeaderOffset);
  syncHeaderOffset();
  refresh();

  window.NMDMarketHistory = {
    refresh,
    setOpen,
    find,
    setHandlers(next) { handlers = { ...handlers, ...next }; }
  };
})();
