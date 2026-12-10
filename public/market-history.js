/* eslint-env browser */
// 查詢歷史紀錄抽屜：每個頁面共用。泡泡按鈕開關，點清單外或按 Esc 也會收回；開啟時清單外無法操作。
// 四個分類（智慧推薦、二手估價、市價查詢、瓦數計算）各存一份紀錄，打開時先顯示目前頁面的分類。
// 各功能頁用 setHandlers 直接在頁面內查看或重新查詢；其他頁面則帶著紀錄編號前往該功能頁。
(function () {
  const root = document.documentElement;
  const money = value => `NT$ ${Number(value || 0).toLocaleString('zh-TW')}`;
  const CATEGORIES = [
    {
      key: 'recommend', label: '智慧推薦', store: 'recommendations', page: '/recommend', requeryLabel: '重新推薦',
      empty: '目前沒有智慧推薦紀錄，產生推薦清單後會自動保存在這裡。',
      title: record => `${money(record.criteria.budget)} · ${{ desktop: '套裝主機', laptop: '筆電', component: '零組件' }[record.criteria.productType] || '推薦'}`,
      meta: record => `${record.criteria.condition === 'used' ? '二手' : '全新'} · ${record.criteria.usage === 'gaming' ? '遊戲' : '文書／影音'} · ${record.result.recommendations.length} 筆推薦`
    },
    {
      key: 'valuation', label: '二手估價', store: 'valuations', page: '/valuation', requeryLabel: '重新估價',
      empty: '目前沒有估價紀錄，估價後會自動保存在這裡。',
      title: record => `${{ cpu: 'CPU', gpu: '顯示卡', motherboard: '主機板', ram: '記憶體' }[record.input.category] || record.input.category} · ${record.input.model}`,
      meta: record => money(record.result.price)
    },
    {
      key: 'market', label: '市價查詢', store: 'marketSearches', page: '/scrape', requeryLabel: '重新查詢',
      empty: '目前沒有市價查詢紀錄，搜尋後會自動保存在這裡。', note: '二手來源不保存商品快照，請重新查詢。',
      title: record => record.criteria.keyword,
      meta: record => `${record.criteria.mode === 'used' ? '二手查詢' : `${record.results.length} 筆${record.criteria.condition === 'new' ? '新品' : '商品'}`} · ${record.criteria.platforms.length} 個通路`,
      chip: record => record.criteria.exclude ? `排除：${record.criteria.exclude}` : '',
      canView: record => record.criteria.mode !== 'used'
    },
    {
      key: 'power', label: '瓦數計算', store: 'powerCalcs', page: '/tools', requeryLabel: '重新計算',
      empty: '目前沒有瓦數計算紀錄，按「計算建議瓦數」後會自動保存在這裡。',
      title: record => `${record.input.cpuLabel} ＋ ${record.input.gpuLabel}`,
      meta: record => `建議 ${record.result.recommendWatt} W 以上 · 預估 ${record.result.totalWatt} W`
    }
  ];
  const byKey = Object.fromEntries(CATEGORIES.map(category => [category.key, category]));
  const path = window.location.pathname.replace(/\.html$/, '').replace(/\/$/, '') || '/';
  const pageCategory = CATEGORIES.find(category => category.page === path);
  let current = (pageCategory || byKey.valuation).key;

  document.body.insertAdjacentHTML('beforeend', `
    <button type="button" class="market-history-bubble" id="market-history-toggle" aria-expanded="false" aria-controls="market-history-drawer" aria-label="開啟查詢歷史紀錄">
      <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4.5h4.5"/><path d="M12 7.5V12l3 2"/></svg>
    </button>
    <div class="market-history-backdrop" id="market-history-backdrop"></div>
    <aside class="market-history-drawer" id="market-history-drawer" aria-labelledby="market-history-title" tabindex="-1" inert>
      <div class="market-history-head">
        <div class="market-history-title-row">
          <h2 id="market-history-title">查詢歷史紀錄</h2>
          <div class="market-history-tabs" role="tablist" aria-label="紀錄分類">
            ${CATEGORIES.map(category => `<button type="button" role="tab" class="market-history-tab" data-category="${category.key}" aria-controls="market-history-list">${category.label}</button>`).join('')}
          </div>
        </div>
        <p id="market-history-note"></p>
      </div>
      <p class="market-history-status" id="market-history-status" role="status" aria-live="polite"></p>
      <div class="market-history-list" id="market-history-list" role="tabpanel"></div>
      <div class="market-history-foot">
        <button type="button" id="market-history-clear" hidden>清除全部</button>
      </div>
    </aside>`);

  const toggle = document.getElementById('market-history-toggle');
  const drawer = document.getElementById('market-history-drawer');
  const backdrop = document.getElementById('market-history-backdrop');
  const list = document.getElementById('market-history-list');
  const status = document.getElementById('market-history-status');
  const note = document.getElementById('market-history-note');
  const clear = document.getElementById('market-history-clear');
  const tabs = [...drawer.querySelectorAll('.market-history-tab')];
  const openPage = (category, action) => record => {
    window.location.href = `${category.page}?history=${encodeURIComponent(record.id)}&historyAction=${action}`;
  };
  const handlers = Object.fromEntries(CATEGORIES.map(category => [category.key, { view: openPage(category, 'view'), requery: openPage(category, 'requery') }]));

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
    toggle.setAttribute('aria-label', open ? '收回查詢歷史紀錄' : '開啟查詢歷史紀錄');
    if (open) drawer.focus({ preventScroll: true });
  }

  function select(key) {
    current = key;
    tabs.forEach(tab => {
      const active = tab.dataset.category === key;
      tab.classList.toggle('is-active', active);
      tab.setAttribute('aria-selected', String(active));
    });
    return refresh(key);
  }

  // 只重畫目前顯示的分類；其他分類下次切換時才讀取。
  async function refresh(key = current) {
    if (key !== current) return;
    const category = byKey[key];
    note.textContent = `只存在這個瀏覽器，最多 20 筆。${category.note || ''}`;
    try {
      const records = await window.NMDHistory.list(category.store);
      if (key !== current) return;
      list.replaceChildren();
      clear.hidden = records.length === 0;
      if (!records.length) {
        status.textContent = category.empty;
        return;
      }
      status.textContent = '';
      records.forEach(record => {
        const entry = document.createElement('article');
        entry.className = 'history-entry';
        const summary = document.createElement('div');
        summary.className = 'market-history-summary';
        const title = document.createElement('strong');
        title.textContent = category.title(record);
        title.title = title.textContent;
        const meta = document.createElement('span');
        meta.className = 'market-history-meta';
        meta.textContent = `${shortDate(record.createdAt)} · ${category.meta(record)}`;
        summary.append(title, meta);
        const chip = category.chip ? category.chip(record) : '';
        if (chip) {
          const exclude = document.createElement('span');
          exclude.className = 'market-history-exclude';
          exclude.textContent = chip;
          summary.appendChild(exclude);
        }
        const actions = document.createElement('div');
        actions.className = 'history-actions';
        for (const [label, action] of [
          ['查看結果', () => { setOpen(false); handlers[key].view(record); }],
          [category.requeryLabel, () => { setOpen(false); handlers[key].requery(record); }],
          ['刪除', async () => {
            try {
              await window.NMDHistory.remove(category.store, record.id);
              await refresh(key);
            } catch (_) {
              status.textContent = '刪除紀錄失敗，請稍後再試。';
            }
          }]
        ].filter(([label]) => label !== '查看結果' || !category.canView || category.canView(record))) {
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
      list.replaceChildren();
      clear.hidden = true;
      status.textContent = `此瀏覽器目前無法使用歷史紀錄，${category.label}仍可正常使用。`;
    }
  }

  async function find(key, id) {
    const records = await window.NMDHistory.list(byKey[key].store);
    return records.find(record => String(record.id) === String(id)) || null;
  }

  // 從其他頁面的抽屜過來時（?history=編號&historyAction=view|requery），找出紀錄並清掉網址參數。
  async function pending(key) {
    const params = new URLSearchParams(window.location.search);
    const id = params.get('history');
    const action = params.get('historyAction');
    if (!id || !['view', 'requery'].includes(action)) return null;
    window.history.replaceState(null, '', window.location.pathname);
    try {
      const record = await find(key, id);
      return record ? { record, action } : null;
    } catch (_) {
      return null;
    }
  }

  toggle.addEventListener('click', () => setOpen(!root.classList.contains('market-history-open')));
  backdrop.addEventListener('click', () => setOpen(false));
  tabs.forEach(tab => tab.addEventListener('click', () => select(tab.dataset.category)));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && root.classList.contains('market-history-open')) {
      setOpen(false);
      toggle.focus();
    }
  });
  clear.addEventListener('click', async () => {
    const category = byKey[current];
    if (!window.confirm(`確定要清除所有${category.label}歷史紀錄嗎？`)) return;
    try {
      await window.NMDHistory.clear(category.store);
      await refresh(category.key);
    } catch (_) {
      status.textContent = '清除紀錄失敗，請稍後再試。';
    }
  });
  window.addEventListener('resize', syncHeaderOffset);
  window.addEventListener('load', syncHeaderOffset);
  syncHeaderOffset();
  select(current);

  window.NMDHistoryDrawer = {
    refresh,
    setOpen,
    find,
    pending,
    setHandlers(key, next) { handlers[key] = { ...handlers[key], ...next }; }
  };
  // 市價查詢頁原本的介面。
  window.NMDMarketHistory = {
    refresh: () => refresh('market'),
    setOpen,
    find: id => find('market', id),
    setHandlers: next => window.NMDHistoryDrawer.setHandlers('market', next)
  };
})();
