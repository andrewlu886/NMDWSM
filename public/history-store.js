/* eslint-env browser */
(function () {
  const DATABASE_NAME = 'nmdwsm-history';
  const MAX_RECORDS = 20;
  // Version 2 adds the recommendation and power-calculator stores.
  const DATABASE_VERSION = 2;
  const STORES = new Set(['valuations', 'marketSearches', 'recommendations', 'powerCalcs']);
  let database = null;
  let request = null;
  let blocked = false;
  let waiting = [];

  function settle(error) {
    const callers = waiting;
    waiting = [];
    callers.forEach(({ resolve, reject }) => (error ? reject(error) : resolve(database)));
  }

  // One open request at a time. An upgrade blocked by an older page in another tab fails fast for every
  // caller and keeps waiting; once that tab closes or reloads, the same request opens the database.
  function openDatabase() {
    if (!window.indexedDB) return Promise.reject(new Error('此瀏覽器不支援本機歷史紀錄。'));
    if (database) return Promise.resolve(database);
    if (!request) {
      blocked = false;
      request = window.indexedDB.open(DATABASE_NAME, DATABASE_VERSION);
      const opening = request;
      opening.onupgradeneeded = () => {
        for (const name of STORES) {
          if (!opening.result.objectStoreNames.contains(name)) {
            opening.result.createObjectStore(name, { keyPath: 'id', autoIncrement: true });
          }
        }
      };
      opening.onsuccess = () => {
        database = opening.result;
        blocked = false;
        // Let a newer page in another tab upgrade the database instead of being blocked by this one.
        database.onversionchange = () => {
          database.close();
          database = null;
          request = null;
        };
        settle(null);
      };
      opening.onerror = () => {
        request = null;
        settle(opening.error || new Error('無法開啟歷史紀錄。'));
      };
      opening.onblocked = () => {
        blocked = true;
        settle(new Error('歷史紀錄資料庫正在被其他分頁使用，請重新整理或關閉其他分頁。'));
      };
    }
    if (blocked) return Promise.reject(new Error('歷史紀錄資料庫正在被其他分頁使用，請重新整理或關閉其他分頁。'));
    return new Promise((resolve, reject) => waiting.push({ resolve, reject }));
  }

  async function run(storeName, mode, work) {
    if (!STORES.has(storeName)) throw new Error('不支援的歷史紀錄類別。');
    const database = await openDatabase();
    return new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, mode);
      let value;
      transaction.oncomplete = () => resolve(value);
      transaction.onerror = () => reject(transaction.error);
      transaction.onabort = () => reject(transaction.error || new Error('歷史紀錄操作失敗。'));
      work(transaction.objectStore(storeName), result => { value = result; });
    });
  }

  function add(storeName, record) {
    return run(storeName, 'readwrite', (store, setValue) => {
      const request = store.add({ ...record, createdAt: new Date().toISOString() });
      request.onsuccess = () => {
        setValue(request.result);
        const keysRequest = store.getAllKeys();
        keysRequest.onsuccess = () => {
          const excess = keysRequest.result.length - MAX_RECORDS;
          if (excess > 0) keysRequest.result.slice(0, excess).forEach(key => store.delete(key));
        };
      };
    });
  }

  function list(storeName) {
    return run(storeName, 'readonly', (store, setValue) => {
      const request = store.getAll();
      request.onsuccess = () => setValue(request.result.reverse());
    });
  }

  function remove(storeName, id) {
    return run(storeName, 'readwrite', store => store.delete(id));
  }

  function clear(storeName) {
    return run(storeName, 'readwrite', store => store.clear());
  }

  window.NMDHistory = { add, list, remove, clear };
})();
