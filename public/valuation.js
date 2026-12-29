/* eslint-env browser */
document.addEventListener('DOMContentLoaded', () => {
    const form = document.getElementById('valuation-form');
    const categoryInput = document.getElementById('category');
    const modelInput = document.getElementById('model');
    const modelIdInput = document.getElementById('model-id');
    const suggestions = document.getElementById('model-suggestions');
    const modelListToggle = document.getElementById('model-list-toggle');
    const modelHint = document.getElementById('model-hint');
    const extensionField = document.getElementById('extension-field');
    const extensionSelect = document.getElementById('extension-registered');
    const totalWarrantyInput = document.getElementById('total-warranty-months');
    const cpuWarrantySelect = document.getElementById('cpu-warranty-months');
    const elapsedMonthsInput = document.getElementById('elapsed-months');
    const totalWarrantyLabel = document.getElementById('total-warranty-label');
    const totalWarrantyHint = document.getElementById('total-warranty-hint');
const warrantyMonthsField = document.getElementById('warranty-months-field');
    const elapsedMonthsHint = document.getElementById('elapsed-months-hint');
    const warrantyResultRow = document.getElementById('result-warranty-row');
    const detectedPanel = document.getElementById('detected-hardware');
    const submitButton = document.getElementById('valuation-submit');
    const formMessage = document.getElementById('form-message');
    const resultEmpty = document.getElementById('result-empty');
    const resultContent = document.getElementById('result-content');
    const resultEmptyTitle = resultEmpty.querySelector('h3');
    const resultEmptyText = resultEmpty.querySelector('p');
    const originalPriceInput = document.getElementById('original-price');
    const originalPriceLabel = document.getElementById('original-price-label');
    const originalPriceHint = document.getElementById('original-price-hint');
    const snapshotLabel = document.getElementById('valuation-snapshot');
    let searchTimer;
    let searchController;
    let modelListController;
    const modelListCache = {};
    let selectedModel = null;
    let resultRequestId = 0;

    const categoryNames = {
        cpu: 'CPU',
        gpu: '顯示卡',
        motherboard: '主機板',
        ram: '記憶體'
    };
    const matchLabels = {
        exact_model: '精確型號',
        series: '系列保固規則',
        brand_category: '品牌分類保固規則',
        category_default: '分類預設資料',
        user_input: '使用者填寫資料'
    };
    const fieldExamples = {
        cpu: { model: '例如：Intel Core i5 14400' },
        gpu: { model: '例如：GIGABYTE AORUS RTX5070 MASTER 12G' },
        motherboard: { model: '例如：ASUS TUF GAMING B650-PLUS WIFI' },
        ram: { model: '例如：Kingston Fury Beast DDR5-6000 32GB' }
    };

    function formatMoney(value) {
        return `NT$ ${Number(value || 0).toLocaleString('zh-TW')}`;
    }

    function resetResult(category) {
        resultRequestId += 1;
        resultEmpty.hidden = true;
        resultContent.hidden = false;
        clearResultDetails(category);
        submitButton.disabled = false;
        submitButton.textContent = '開始估價';
    }

    function clearResultDetails(category) {
        snapshotLabel.hidden = true;
        document.getElementById('result-category').textContent = categoryNames[category];
        document.getElementById('result-price').textContent = formatMoney(0);
        document.getElementById('result-range').textContent = '—';
        document.getElementById('result-model').textContent = '—';
        document.getElementById('result-warranty').textContent = '—';
        document.getElementById('result-note').textContent = '';
        warrantyResultRow.hidden = category === 'ram';
    }

    function normalizeModel(value) {
        return String(value || '')
            .normalize('NFKC')
            .toUpperCase()
            .replace(/[^A-Z0-9]/g, '');
    }

    function supportsFiveYearCpuWarranty(model) {
        if (categoryInput.value !== 'cpu') return false;
        const normalized = String(model || '').normalize('NFKC').toUpperCase();
        const match = normalized.match(/(?:CORE\s*)?I([579])[-\s]*(\d{4,5})/);
        if (!match) return false;
        const generation = Math.floor(Number(match[2]) / 1000);
        return generation === 13 || generation === 14;
    }

    function syncWarrantyPreset() {
        const months = totalWarrantyInput.value;
        cpuWarrantySelect.value = ['36', '60'].includes(months) ? months : months ? 'custom' : '';
    }

    function updateCpuWarrantyControl(model) {
        const isRam = categoryInput.value === 'ram';
        warrantyMonthsField.hidden = isRam;
        totalWarrantyInput.disabled = isRam;
        totalWarrantyInput.required = !isRam;
        cpuWarrantySelect.disabled = isRam;
        if (isRam) {
            totalWarrantyInput.value = '';
            cpuWarrantySelect.value = '';
            totalWarrantyLabel.htmlFor = 'elapsed-months';
            totalWarrantyHint.textContent = '記憶體估價不使用保固月數，僅依購買時間與公式計算。';
            elapsedMonthsHint.textContent = '請填記憶體已使用幾個月。';
            return;
        }
        elapsedMonthsHint.textContent = '請填從購買或保固起算至今已經過幾個月。';
        totalWarrantyLabel.htmlFor = 'total-warranty-months';
        totalWarrantyHint.textContent = supportsFiveYearCpuWarranty(model)
            ? '此 CPU 可選 36／60 個月，也可依實際保固自行輸入；最多 100 字。'
            : '可選 36／60 個月，或自行輸入；最多 100 字。';
        syncWarrantyPreset();
    }

    for (const input of form.querySelectorAll('input[type="number"]')) {
        input.addEventListener('input', () => {
            if (input.value.length > 100) input.value = input.value.slice(0, 100);
        });
    }
    cpuWarrantySelect.addEventListener('change', () => {
        if (cpuWarrantySelect.value === 'custom') {
            totalWarrantyInput.value = '';
            totalWarrantyInput.focus();
        } else {
            totalWarrantyInput.value = cpuWarrantySelect.value;
        }
    });
    totalWarrantyInput.addEventListener('input', syncWarrantyPreset);

    function clearAutoFilledPrice() {
        if (originalPriceInput.dataset.autoFilled) {
            originalPriceInput.value = '';
            delete originalPriceInput.dataset.autoFilled;
        }
    }

    function applyCpuPrice(item) {
        if (!item || !item.cpuPricing) return false;
        originalPriceInput.value = item.cpuPricing.referencePriceNtd;
        originalPriceInput.dataset.autoFilled = 'cpu';
        originalPriceHint.textContent =
            `已辨識 ${item.canonicalModel}，自動填入新品參考價 ${formatMoney(item.cpuPricing.referencePriceNtd)}（${item.cpuPricing.sourceName}，查價 ${item.cpuPricing.sourceCheckedAt}）。可直接修改，估價會以欄位內價格計算。`;
        return true;
    }

    function applyPrice(item) {
        if (item.referencePrice) {
            const price = item.referencePrice;
            originalPriceInput.required = categoryInput.value !== 'gpu';
            originalPriceInput.value = price.priceNtd;
            originalPriceInput.dataset.autoFilled = 'reference';
            originalPriceLabel.textContent = price.basis === 'chipset_base'
                ? '估價參考價（NTD，非新品售價）'
                : price.basis === 'retail_fallback' ? '截圖商品單買價（NTD，基準價例外）'
                    : '新品參考價（NTD）';
            originalPriceHint.textContent = price.basis === 'chipset_base' && price.productPriceNtd
                ? `截圖商品單買價 ${formatMoney(price.productPriceNtd)}（${price.productPriceSource}）；估價使用 ${formatMoney(price.priceNtd)}。修改後以欄位價格估價。`
                : `已帶入 ${formatMoney(price.priceNtd)} · 依主機板系列估算（來源：${price.source}）。修改後會以欄位內價格估價。`;
            return true;
        }
        if (applyCpuPrice(item)) return true;
        if (item.gpuPricing) {
            originalPriceInput.value = item.gpuPricing.launchPriceNtd;
            originalPriceInput.dataset.autoFilled = 'amd';
            originalPriceLabel.textContent = '模型發售價（NTD）';
            originalPriceHint.textContent = `已帶入 ${item.canonicalModel} 的模型發售價 ${formatMoney(item.gpuPricing.launchPriceNtd)}。修改後會以欄位內價格估價。`;
            return true;
        }
        clearAutoFilledPrice();
        originalPriceInput.required = true;
        originalPriceHint.textContent = '此型號尚未收錄新品參考價，請手動輸入。';
        return false;
    }

    function applyAmdGpuPrice(items, query) {
        hideSuggestions();
        const normalizedQuery = normalizeModel(query);
        const matched = items
            .filter((item) => item.gpuPricing && normalizedQuery.includes(normalizeModel(item.canonicalModel)))
            .sort((left, right) => normalizeModel(right.canonicalModel).length - normalizeModel(left.canonicalModel).length)[0];

        if (!matched) {
            clearAutoFilledPrice();
            originalPriceHint.textContent = '尚未辨識到已收錄的 AMD 型號，請手動填寫新品參考價。';
            return;
        }

        modelIdInput.value = matched.id;
        originalPriceInput.value = matched.gpuPricing.launchPriceNtd;
        originalPriceInput.dataset.autoFilled = 'amd';
        originalPriceLabel.textContent = '模型發售價（NTD）';
        originalPriceHint.textContent =
            `已辨識 ${matched.canonicalModel}，自動填入模型發售價 ${formatMoney(matched.gpuPricing.launchPriceNtd)}。修改後會以欄位內價格估價。`;
        showDetected(matched);
    }

    function formatWarranty(warranty) {
        if (!warranty) return '尚未查詢';
        if (warranty.type === 'limited_lifetime') return '有限終身保固（以原廠條款為準）';
        if (warranty.isExpired) return `共 ${warranty.totalMonths} 個月，已過保 ${warranty.expiredByMonths} 個月`;
        const extensionText = warranty.registrationApplied ? '（已計入登錄延保）' : '';
        return `共 ${warranty.totalMonths} 個月，剩餘 ${warranty.remainingMonths} 個月${extensionText}`;
    }

    function formatDate(value) {
        return new Date(value).toLocaleString('zh-TW');
    }

    function renderValuationResult(result, payload, snapshotDate) {
        resultEmpty.hidden = true;
        resultContent.hidden = false;
        snapshotLabel.hidden = !snapshotDate;
        if (snapshotDate) snapshotLabel.textContent = `查詢當時的估價（${formatDate(snapshotDate)}），不會自動重新估價。`;
        document.getElementById('result-category').textContent = categoryNames[payload.category] || payload.category;
        document.getElementById('result-price').textContent = formatMoney(result.price);
        document.getElementById('result-range').textContent =
            `${formatMoney(result.range.min)} – ${formatMoney(result.range.max)}`;
        document.getElementById('result-model').textContent =
            `${result.hardware.canonicalBrand} ${result.hardware.canonicalModel}`;
        document.getElementById('result-warranty').textContent = formatWarranty(result.warranty);
        warrantyResultRow.hidden = payload.category === 'ram';
        const nvidiaNote = result.calculation?.profileSourceModel
            ? `${result.estimatedModelProfile
                ? `已借用 ${result.profileSourceModel} 係數估價；跨系列係數為推估值，不代表此型號的實測資料。`
                : '已套用 NVIDIA RTX 50 公式。'}（k=${result.calculation.k}，g=${result.calculation.warrantyRate}${result.calculation.estimatedWarrantyRate ? '，此保固係數為推算值' : ''}）；過保後不再增加衰減。`
            : '';
        document.getElementById('result-note').textContent =
            [result.aiReview?.userSummary, result.fallbackReason, nvidiaNote,
                payload.category === 'ram' ? '' : result.warranty.note]
                .filter(Boolean).join(' ');
    }

    function savedResult(result) {
        return {
            price: result.price,
            range: result.range,
            hardware: {
                canonicalBrand: result.hardware.canonicalBrand,
                canonicalModel: result.hardware.canonicalModel
            },
            warranty: result.warranty,
            aiReview: result.aiReview,
            fallbackReason: result.fallbackReason,
            calculation: result.calculation,
            estimatedModelProfile: result.estimatedModelProfile,
            profileSourceModel: result.profileSourceModel
        };
    }

    function restoreInput(input) {
        if (categoryInput.value !== input.category) {
            document.querySelector(`.category-tab[data-category="${input.category}"]`)?.click();
        }
        if (searchController) searchController.abort();
        window.clearTimeout(searchTimer);
        hideSuggestions();
        clearDetected();
        modelInput.value = input.model;
        modelIdInput.value = input.modelId ?? '';
        originalPriceInput.value = input.originalPrice;
        originalPriceInput.dataset.userEdited = 'true';
        delete originalPriceInput.dataset.autoFilled;
        updateCpuWarrantyControl(input.model);
        if (input.category !== 'ram') {
            totalWarrantyInput.value = input.totalWarrantyMonths;
            syncWarrantyPreset();
        }
        elapsedMonthsInput.value = input.elapsedMonths;
        extensionSelect.value = input.extensionRegistered || 'unknown';
        formMessage.textContent = '';
    }

    // 估價紀錄在共用的歷史紀錄抽屜（market-history.js）；這頁直接在頁面內查看或重新估價。
    const historyHandlers = {
        view(record) {
            resultRequestId += 1;
            submitButton.disabled = false;
            submitButton.textContent = '開始估價';
            formMessage.textContent = '';
            renderValuationResult(record.result, record.input, record.createdAt);
        },
        requery(record) {
            restoreInput(record.input);
            form.requestSubmit();
        }
    };
    window.NMDHistoryDrawer.setHandlers('valuation', historyHandlers);

    function showDetected(item) {
        selectedModel = item;
        detectedPanel.hidden = false;
        document.getElementById('detected-model').textContent =
            item.canonicalModel.startsWith(item.manufacturer)
                ? item.canonicalModel : `${item.manufacturer} ${item.canonicalModel}`;
        extensionField.hidden = !item.warranty.extensionAvailable;
        if (!item.warranty.extensionAvailable) extensionSelect.value = 'unknown';
        updateCpuWarrantyControl(item.canonicalModel);
    }

    function clearDetected() {
        selectedModel = null;
        modelIdInput.value = '';
        detectedPanel.hidden = true;
        extensionField.hidden = true;
        extensionSelect.value = 'unknown';
    }

    function hideSuggestions() {
        if (modelListController) modelListController.abort();
        suggestions.hidden = true;
        suggestions.classList.remove('is-full-list');
        modelListToggle.setAttribute('aria-expanded', 'false');
        suggestions.replaceChildren();
    }

    function chooseModel(item) {
        modelInput.value = item.canonicalModel;
        modelIdInput.value = item.id;
        delete originalPriceInput.dataset.userEdited;
        applyPrice(item);
        showDetected(item);
        hideSuggestions();
    }

    function suggestionButton(item, onSelect) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'model-suggestion';
        button.setAttribute('role', 'option');
        const title = document.createElement('strong');
        title.textContent = item.canonicalModel.startsWith(item.manufacturer)
            ? item.canonicalModel : `${item.manufacturer} ${item.canonicalModel}`;
        const detail = document.createElement('span');
        const price = item.referencePrice?.priceNtd ?? item.cpuPricing?.referencePriceNtd ?? item.gpuPricing?.launchPriceNtd;
        detail.textContent = item.referencePrice?.basis === 'chipset_base' && item.referencePrice.productPriceNtd
            ? `商品單買價 ${formatMoney(item.referencePrice.productPriceNtd)} · 估價基準價 ${formatMoney(price)}`
            : `${item.series} · ${price == null ? '尚無參考價' : formatMoney(price)}${item.referencePrice?.basis === 'chipset_base' ? '（估價參考價）' : item.referencePrice?.basis === 'retail_fallback' ? '（使用商品價）' : ''}`;
        button.append(title, detail);
        button.addEventListener('click', () => onSelect(item));
        return button;
    }

    // 從完整清單選取：清單資料不含保固，改用型號查詢取得同一筆的完整資料後再帶入。
    async function chooseListedModel(item) {
        const category = categoryInput.value;
        hideSuggestions();
        modelInput.value = item.canonicalModel;
        try {
            const params = new URLSearchParams({ category, q: item.canonicalModel, limit: '20' });
            const response = await fetch(`/api/valuation/models?${params}`);
            const result = await response.json();
            if (category !== categoryInput.value || modelInput.value !== item.canonicalModel) return;
            const detailed = response.ok && result.success && result.data.find(row => row.id === item.id);
            if (detailed) {
                clearAutoFilledPrice();
                clearDetected();
                updateCpuWarrantyControl(detailed.canonicalModel);
                chooseModel(detailed);
                return;
            }
        } catch {
            // 查不到完整資料時，改走一般輸入流程。
        }
        modelInput.dispatchEvent(new Event('input', { bubbles: true }));
    }

    async function showModelList() {
        const category = categoryInput.value;
        if (searchController) searchController.abort();
        window.clearTimeout(searchTimer);
        if (modelListController) modelListController.abort();
        modelListController = new AbortController();
        const { signal } = modelListController;
        suggestions.replaceChildren();
        const loading = document.createElement('p');
        loading.className = 'model-suggestion-empty';
        loading.textContent = '正在載入已收錄型號…';
        suggestions.appendChild(loading);
        suggestions.classList.add('is-full-list');
        suggestions.hidden = false;
        modelListToggle.setAttribute('aria-expanded', 'true');
        try {
            if (!modelListCache[category]) {
                const response = await fetch(`/api/valuation/model-options?category=${encodeURIComponent(category)}`, { signal });
                const result = await response.json();
                if (!response.ok || !result.success) throw new Error(result.message || '型號清單載入失敗');
                modelListCache[category] = window.NMDValuationModelOrder.groupValuationModels(category, result.data);
            }
            if (signal.aborted || category !== categoryInput.value) return;
            suggestions.replaceChildren();
            modelListCache[category].forEach((group) => {
                const heading = document.createElement('p');
                heading.className = 'model-suggestion-group';
                heading.textContent = group.label;
                suggestions.appendChild(heading);
                group.items.forEach(item => suggestions.appendChild(suggestionButton(item, chooseListedModel)));
            });
        } catch (error) {
            if (error.name === 'AbortError') return;
            loading.textContent = '型號清單暫時無法載入，仍可直接輸入型號搜尋。';
        }
    }

    function renderSuggestions(items) {
        suggestions.replaceChildren();
        suggestions.classList.remove('is-full-list');
        modelListToggle.setAttribute('aria-expanded', 'false');
        if (!items.length) {
            const empty = document.createElement('p');
            empty.className = 'model-suggestion-empty';
            empty.textContent = '找不到精確型號，仍可使用分類預設保固進行測試。';
            suggestions.appendChild(empty);
            suggestions.hidden = false;
            return;
        }
        items.forEach(item => suggestions.appendChild(suggestionButton(item, chooseModel)));
        suggestions.hidden = false;
    }

    async function searchModels() {
        const category = categoryInput.value;
        const query = modelInput.value.trim();
        if (!['cpu', 'gpu', 'motherboard', 'ram'].includes(category) || query.length < 2) {
            hideSuggestions();
            return;
        }
        if (searchController) searchController.abort();
        searchController = new AbortController();
        const params = new URLSearchParams({
            category,
            q: query,
            limit: '8'
        });
        try {
            const response = await fetch(`/api/valuation/models?${params}`, {
                signal: searchController.signal
            });
            const result = await response.json();
            if (!response.ok || !result.success) throw new Error(result.message || '型號查詢失敗');
            if (category !== categoryInput.value || query !== modelInput.value.trim()) return;
            renderSuggestions(result.data);
            const normalizedQuery = normalizeModel(query);
            const exactMatch = result.data.find(
                (item) => normalizeModel(item.canonicalModel) === normalizedQuery
                    || normalizeModel(`${item.manufacturer} ${item.canonicalModel}`) === normalizedQuery
            );
            if (exactMatch) {
                modelIdInput.value = exactMatch.id;
                if (!originalPriceInput.dataset.userEdited) applyPrice(exactMatch);
                showDetected(exactMatch);
            }
        } catch (error) {
            if (error.name !== 'AbortError') {
                formMessage.textContent = '型號建議暫時無法載入，仍可手動填寫。';
            }
        }
    }

    function scheduleSearch() {
        window.clearTimeout(searchTimer);
        searchTimer = window.setTimeout(searchModels, 180);
    }

    modelInput.addEventListener('input', () => {
        if (searchController) searchController.abort();
        clearAutoFilledPrice();
        delete originalPriceInput.dataset.userEdited;
        clearDetected();
        hideSuggestions();
        updateCpuWarrantyControl(modelInput.value);
        if (categoryInput.value === 'gpu') {
            originalPriceHint.textContent = '正在查詢顯示卡型號與參考價…';
        } else if (categoryInput.value === 'cpu') {
            originalPriceHint.textContent = '正在查詢已收錄的 CPU 新品價格…';
        } else if (categoryInput.value === 'motherboard') {
            originalPriceHint.textContent = '正在查詢主機板商品與估價參考價…';
        } else if (categoryInput.value === 'ram') {
            originalPriceHint.textContent = '正在查詢記憶體型號與截圖參考價…';
        }
        scheduleSearch();
    });
    modelInput.addEventListener('focus', scheduleSearch);
    modelListToggle.addEventListener('click', () => {
        if (suggestions.classList.contains('is-full-list') && !suggestions.hidden) hideSuggestions();
        else showModelList();
    });
    function closeSuggestionsByKey(event) {
        if (event.key !== 'Escape') return;
        window.clearTimeout(searchTimer);
        if (searchController) searchController.abort();
        hideSuggestions();
    }
    suggestions.addEventListener('keydown', (event) => {
        // 先把焦點移回輸入框（會排定一次搜尋），再一併取消。
        if (event.key === 'Escape') modelInput.focus();
        closeSuggestionsByKey(event);
    });
    modelInput.addEventListener('keydown', closeSuggestionsByKey);
    originalPriceInput.addEventListener('input', () => {
        delete originalPriceInput.dataset.autoFilled;
        originalPriceInput.dataset.userEdited = 'true';
        originalPriceHint.textContent = Number(originalPriceInput.value) > 0
            ? `已改為 ${formatMoney(originalPriceInput.value)}；估價會以目前欄位價格計算。`
            : '請填入大於 0 的價格；已收錄型號也可重新選取來帶入參考價。';
    });
    document.addEventListener('click', (event) => {
        if (!event.target.closest('.model-search-field')) hideSuggestions();
    });

    document.querySelectorAll('.category-tab').forEach((tab) => {
        tab.addEventListener('click', () => {
            if (searchController) searchController.abort();
            window.clearTimeout(searchTimer);
            document.querySelectorAll('.category-tab').forEach((item) => {
                const active = item === tab;
                item.classList.toggle('active', active);
                item.setAttribute('aria-selected', String(active));
            });
            categoryInput.value = tab.dataset.category;
            resetResult(tab.dataset.category);
            modelInput.value = '';
            originalPriceInput.value = '';
            delete originalPriceInput.dataset.autoFilled;
            delete originalPriceInput.dataset.userEdited;
            totalWarrantyInput.value = '';
            cpuWarrantySelect.value = '';
            modelInput.placeholder = fieldExamples[tab.dataset.category].model;
            clearDetected();
            hideSuggestions();
            formMessage.textContent = '';
const isGpu = categoryInput.value === 'gpu';
            originalPriceInput.required = !isGpu;
            originalPriceLabel.textContent = tab.dataset.category === 'motherboard'
                ? '商品價／估價參考價（NTD）'
                : tab.dataset.category === 'ram' ? '原價（NTD）' : '新品參考價（NTD）';
            originalPriceHint.textContent = {
                cpu: '選取已收錄 CPU 可帶入新品參考價；修改後以欄位內價格估價。',
                gpu: '',
                motherboard: '商品單買價與估價參考價分開顯示；沒有參考價時才使用截圖商品價。',
                ram: '選取已收錄記憶體可帶入截圖單條／整組參考價。'
            }[tab.dataset.category];
            const hasAutocomplete = ['cpu', 'gpu', 'motherboard', 'ram'].includes(tab.dataset.category);
            modelHint.textContent = hasAutocomplete
                ? '輸入至少 2 個字元即可搜尋型號，最多 100 字。'
                : tab.dataset.category === 'gpu'
                    ? '請手動輸入完整顯示卡型號，系統會在送出後辨識保固資料。'
                    : '完整型號最多 100 字。';
            updateCpuWarrantyControl('');
        });
    });

    form.addEventListener('submit', async (event) => {
        event.preventDefault();
        if (!form.reportValidity()) return;
        const requestId = ++resultRequestId;
        submitButton.disabled = true;
        submitButton.textContent = '處理中...';
        formMessage.textContent = '';
        const payload = {
            category: categoryInput.value,
            brand: '',
            model: modelInput.value.trim(),
            modelId: modelIdInput.value ? Number(modelIdInput.value) : null,
            originalPrice: Number(document.getElementById('original-price').value),
            totalWarrantyMonths: Number(totalWarrantyInput.value),
            elapsedMonths: Number(elapsedMonthsInput.value),
            extensionRegistered: extensionSelect.value,
condition: 'good',
            details: {}
        };
        if (payload.category === 'ram') delete payload.totalWarrantyMonths;

        try {
            clearResultDetails(payload.category);
            resultEmptyTitle.textContent = '等待估價資料';
            resultEmptyText.textContent = '完成左側欄位後，估價結果會顯示在這裡。';
            resultContent.hidden = true;
            resultEmpty.hidden = false;
            const response = await fetch('/api/valuation', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const result = await response.json();
            if (requestId !== resultRequestId || payload.category !== categoryInput.value) return;
            if (!response.ok || !result.success) throw new Error(result.message || '估價失敗');

            renderValuationResult(result, payload);
            detectedPanel.hidden = false;
            document.getElementById('detected-model').textContent =
                result.hardware.canonicalModel.startsWith(result.hardware.canonicalBrand)
                    ? result.hardware.canonicalModel
                    : `${result.hardware.canonicalBrand} ${result.hardware.canonicalModel}`;
            extensionField.hidden = !result.warranty.extensionAvailable;
            try {
                await window.NMDHistory.add('valuations', { input: payload, result: savedResult(result) });
                await window.NMDHistoryDrawer.refresh('valuation');
            } catch (_) {
                formMessage.textContent = '此次估價未能儲存；估價結果仍可正常查看。';
            }
        } catch (error) {
            if (requestId === resultRequestId) {
                formMessage.textContent = error.message || '估價失敗，請稍後再試。';
                if (error.message === '目前尚未支援此型號') {
                    resultEmptyTitle.textContent = error.message;
                    resultEmptyText.textContent = '此型號目前沒有適用的估價公式，因此不提供估價金額。';
                }
            }
        } finally {
            if (requestId === resultRequestId) {
                submitButton.disabled = false;
                submitButton.textContent = '開始估價';
            }
        }
    });

    const initialParams = new URLSearchParams(window.location.search);
    const initialCategory = initialParams.get('category');
    if (['cpu', 'ram', 'gpu', 'motherboard'].includes(initialCategory)) {
        document.querySelector(`.category-tab[data-category="${initialCategory}"]`)?.click();
    }
    const initialModel = initialParams.get('model');
    const shouldAutoCalculate = initialParams.get('calculate') === '1';
    if (initialModel) {
        modelInput.value = initialModel;
        if (shouldAutoCalculate) {
            updateCpuWarrantyControl(initialModel);
            hideSuggestions();
        } else {
            modelInput.dispatchEvent(new Event('input', { bubbles: true }));
        }
    }
    const initialMonths = initialParams.get('elapsedMonths');
    if (initialMonths !== null && /^\d+$/.test(initialMonths)) {
        document.getElementById('elapsed-months').value = initialMonths;
    }
    const initialWarrantyMonths = initialParams.get('totalWarrantyMonths');
    if (initialWarrantyMonths !== null && /^\d+$/.test(initialWarrantyMonths)) {
        totalWarrantyInput.value = initialWarrantyMonths;
        cpuWarrantySelect.value = initialWarrantyMonths;
    }
    const initialModelId = initialParams.get('modelId');
    if (initialModelId && /^\d+$/.test(initialModelId)) modelIdInput.value = initialModelId;
    const initialPrice = Number(initialParams.get('originalPrice'));
    if (Number.isFinite(initialPrice) && initialPrice > 0) {
        originalPriceInput.value = String(initialPrice);
        originalPriceInput.dispatchEvent(new Event('input', { bubbles: true }));
    }

    if (shouldAutoCalculate) {
        window.setTimeout(() => {
            window.clearTimeout(searchTimer);
            if (searchController) searchController.abort();
            hideSuggestions();
            form.requestSubmit();
        }, 0);
    }

    // 從其他頁面的歷史紀錄抽屜過來時，依紀錄編號查看或重新估價。
    window.NMDHistoryDrawer.pending('valuation').then(found => {
        if (found) historyHandlers[found.action](found.record);
    });

});
