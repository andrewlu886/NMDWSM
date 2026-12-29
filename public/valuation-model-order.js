/* eslint-env browser, node */
// 估價頁「完整型號」下拉清單：依型號、架構、記憶體由小到大排列並分組。
// 只排序與分組，不改型號資料；名稱解析不到的型號放在最後的「其他型號」。
(function (root) {
    const UNKNOWN = 9999;
    const rank = (list, value) => {
        const index = list.indexOf(value);
        return index < 0 ? list.length : index;
    };

    function cpuOrder(name) {
        const text = name.toUpperCase();
        const ultra = text.match(/ULTRA\s*[3579]\s*(\d{3})([A-Z]*)(\s*PLUS)?/);
        if (ultra) {
            return {
                group: 'Intel Core Ultra 200S',
                keys: [0, 99, Number(ultra[1]), ultra[3] ? 1 : 0, rank(['', 'F', 'K', 'KF'], ultra[2])]
            };
        }
        const core = text.match(/I[3579]-?(\d{2})(\d{3})([A-Z]*)/);
        if (core) {
            return {
                group: `Intel Core 第 ${core[1]} 代`,
                keys: [0, Number(core[1]), Number(core[1] + core[2]), 0, rank(['', 'F', 'K', 'KF', 'KS'], core[3])]
            };
        }
        const ryzen = text.match(/RYZEN\s*[3579]\s*(\d{4})([A-Z0-9]*)/);
        if (ryzen) {
            const series = Math.floor(Number(ryzen[1]) / 1000) * 1000;
            return {
                group: `AMD Ryzen ${series} 系列`,
                keys: [1, series, Number(ryzen[1]), 0, rank(['', 'F', 'G', 'GT', 'X', 'XT', 'X3D', 'X3D2'], ryzen[2])]
            };
        }
        return null;
    }

    function gpuMemory(text) {
        const match = text.match(/(?<![A-Z0-9])O?(\d{1,2})\s*GB?(?![A-Z0-9])/);
        return match ? Number(match[1]) : UNKNOWN;
    }

    function gpuOrder(name) {
        const text = name.toUpperCase();
        // 只有晶片名稱（例如 RTX 4060）的通用型號排在同晶片各品牌卡之前。
        const generic = /^(?:RTX|GTX|RX|ARC)\s/.test(text) ? 0 : 1;
        const nvidia = text.match(/(?<![A-Z])(RTX|GTX)\s*-?\s*(\d{3,4})(?:\s*-?\s*(TI\s*SUPER|TI|SUPER)(?![A-Z]))?/);
        if (nvidia) {
            const tier = (nvidia[3] || '').replace(/\s+/g, ' ');
            const label = { 'TI SUPER': 'Ti SUPER', TI: 'Ti', SUPER: 'SUPER' }[tier];
            return {
                group: `GeForce ${nvidia[1]} ${nvidia[2]}${label ? ` ${label}` : ''}`,
                keys: [0, Number(nvidia[2]), rank(['', 'SUPER', 'TI', 'TI SUPER'], tier), generic, gpuMemory(text)]
            };
        }
        const amd = text.match(/(?<![A-Z])RX\s*-?\s*(\d{3,4})(?:\s*(XTX|XT|GRE)(?![A-Z]))?/);
        if (amd) {
            const tier = amd[2] || '';
            return {
                group: `Radeon RX ${amd[1]}${tier ? ` ${tier}` : ''}`,
                keys: [1, Number(amd[1]), rank(['', 'GRE', 'XT', 'XTX'], tier), generic, gpuMemory(text)]
            };
        }
        const arc = text.match(/ARC\s*([AB])(\d{3})/);
        if (arc) {
            return {
                group: `Intel Arc ${arc[1]}${arc[2]}`,
                keys: [2, rank(['A', 'B'], arc[1]) * 1000 + Number(arc[2]), 0, generic, gpuMemory(text)]
            };
        }
        return null;
    }

    function motherboardOrder(name) {
        const text = name.toUpperCase();
        const chipset = text.match(/(?<![A-Z0-9])([ABHQWXZ])(\d)(\d)(\d)(E?)(?!\d)/);
        if (!chipset) return null;
        const [, letter, generation, tens, , extreme] = chipset;
        const amd = letter === 'A' || letter === 'X' || (letter === 'B' && tens !== '6');
        const socket = amd
            ? (Number(generation) >= 6 ? 'AM5' : 'AM4')
            : (generation === '8' ? 'LGA1851' : 'LGA1700');
        const memory = /(?:^|[^A-Z0-9])(?:DDR|D)4(?![0-9])/.test(text) ? 4
            : /(?:^|[^A-Z0-9])(?:DDR|D)5(?![0-9])/.test(text) ? 5 : UNKNOWN;
        // 「晶片組估價基準」這類只寫平台與晶片組的型號排在同晶片組各主機板之前。
        const base = /^(?:AMD|INTEL)\s+(?:AM\d|LGA\d+)\s/.test(text) ? 0 : 1;
        const chip = `${letter}${generation}${tens}${chipset[4]}${extreme}`;
        return {
            group: `${amd ? 'AMD' : 'Intel'} ${socket} · ${chip}`,
            keys: [
                amd ? 1 : 0,
                rank(['LGA1700', 'LGA1851', 'AM4', 'AM5'], socket),
                rank(amd ? ['A', 'B', 'X'] : ['H', 'B', 'Q', 'W', 'Z'], letter),
                Number(`${generation}${tens}${chipset[4]}`),
                extreme ? 1 : 0,
                base,
                memory
            ]
        };
    }

    function ramOrder(name) {
        const text = name.toUpperCase();
        const ddr = text.match(/DDR([345])[-\s]*(\d{4})/);
        const capacity = text.match(/(\d+)\s*GB/);
        if (!ddr || !capacity) return null;
        const latency = text.match(/CL(\d+)/);
        return {
            group: `DDR${ddr[1]} · ${capacity[1]}GB`,
            keys: [Number(ddr[1]), Number(capacity[1]), Number(ddr[2]), latency ? Number(latency[1]) : UNKNOWN]
        };
    }

    const parsers = { cpu: cpuOrder, gpu: gpuOrder, motherboard: motherboardOrder, ram: ramOrder };

    function compareText(left, right) {
        return left.localeCompare(right, 'en', { numeric: true, sensitivity: 'base' });
    }

    // items: [{ canonicalModel, ... }]，回傳 [{ label, items }]，組別與組內都已排好。
    function groupValuationModels(category, items) {
        const parse = parsers[category];
        const rows = (items || []).map(item => {
            const name = String(item.canonicalModel || '');
            return { item, name, order: (parse && parse(name)) || null };
        });
        rows.sort((left, right) => {
            if (!left.order || !right.order) {
                if (left.order !== right.order) return left.order ? -1 : 1;
                return compareText(left.name, right.name);
            }
            const keys = left.order.keys;
            for (let index = 0; index < keys.length; index += 1) {
                const difference = keys[index] - right.order.keys[index];
                if (difference) return difference;
            }
            return compareText(left.name, right.name);
        });
        const groups = [];
        rows.forEach(row => {
            const label = row.order ? row.order.group : '其他型號';
            const last = groups[groups.length - 1];
            if (last && last.label === label) last.items.push(row.item);
            else groups.push({ label, items: [row.item] });
        });
        return groups;
    }

    const api = { groupValuationModels };
    if (typeof module !== 'undefined' && module.exports) module.exports = api;
    else root.NMDValuationModelOrder = api;
})(typeof window !== 'undefined' ? window : globalThis);
