"""Phase-1b offline prototype: one shared gate for every mode (fixes Codex review F1-F5, 2026-11-22).

Not wired into the website. crossread_prototype.py is kept unchanged so the phase-1 numbers stay reproducible.

Gate (every mode, in this order):
  1. policy disabled -> reject.
  2. Collect every complete SKU any engine reads, from printed text and official codes, against all known SKUs
     (model classes plus every SKU in the official table, so out-of-class models still count as conflicts).
     EasyOCR evidence counts at any confidence; Gemma evidence counts from lines without '?' (clear or partial).
     More than one SKU -> conflict. None -> no readable SKU.
  3. The single SKU needs support: EasyOCR confident (>= threshold) printed text or code, or (modes with Gemma)
     a clear Gemma line plus independent EasyOCR evidence for the same SKU at any confidence. strict needs both
     engines' support.
  4. SKU outside the model's classes -> unsupported. 5. Visual heads must agree (same rule as common.decide).
"""
import re
from common import text_matches, brand as sku_brand, family as sku_family
from text_v3 import read_codes
from gemma_transcribe import valid

MODES = ('easy', 'veto_rescue', 'rescue_only', 'strict')


def gemma_evidence_lines(result):
    if not valid(result):
        return [], []
    usable = [l for l in result['lines'] if '?' not in l['text'] and l['legibility'] != 'unreadable']
    support = [(l['text'], 1.0) for l in usable if l['legibility'] == 'clear']
    conflict = [(l['text'], 1.0) for l in usable]
    return support, conflict


def skus(lines, universe, table, minimum=0):
    printed, _ = text_matches(lines, universe, minimum) if lines else ([], [])
    return set(printed) | set(read_codes(lines, table, minimum).values())


def visual_ok(sku, probs, labels, policy, fam, br):
    order = probs.argsort()[::-1][:policy['topK']]
    ok = sku in [labels[i] for i in order]
    if policy.get('allowFamily') and fam:
        top = max(fam, key=fam.get)
        ok = ok or (top == sku_family(sku) and fam[top] >= policy['familyMinProbability'])
    if policy.get('allowBrand') and br:
        top = max(br, key=br.get)
        ok = ok or (top == sku_brand(sku) and br[top] >= policy['brandMinProbability'])
    return ok


def gate(mode, easy, gemma, labels, table, policy, minimum, probs, fam=None, br=None):
    """Returns (label or None, reason, gemma_used). `gemma` may be None when the mode never calls it."""
    if not policy.get('enabled'):
        return None, 'policy_disabled', False
    universe = sorted(set(labels) | set(table.values()))
    easy_any = skus(easy, universe, table, 0)
    easy_confident = skus(easy, universe, table, minimum)
    use_gemma = mode in ('veto_rescue', 'strict') or (mode == 'rescue_only' and gemma is not None)
    g_support, g_conflict = gemma_evidence_lines(gemma) if use_gemma else ([], [])
    gemma_support = skus(g_support, universe, table) if g_support else set()
    gemma_any = skus(g_conflict, universe, table) if g_conflict else set()
    found = easy_any | gemma_any
    if len(found) > 1:
        return None, 'conflict', use_gemma
    if not found:
        return None, 'no_readable_sku', use_gemma
    sku = next(iter(found))
    if mode == 'strict':
        supported = sku in easy_confident and sku in gemma_support
    else:
        supported = sku in easy_confident or (use_gemma and sku in gemma_support and sku in easy_any)
    if not supported:
        return None, 'text_not_clear_enough', use_gemma
    if sku not in labels:
        return None, 'sku_not_supported', use_gemma
    if not visual_ok(sku, probs, labels, policy, fam, br):
        return None, 'visual_disagrees', use_gemma
    return sku, 'accepted', use_gemma


def decide(mode, easy, gemma_lookup, labels, table, policy, minimum, probs, fam=None, br=None):
    """rescue_only calls Gemma only when the EasyOCR-only gate did not accept (gemma_lookup is called lazily)."""
    if mode == 'rescue_only':
        label, reason, _ = gate('easy', easy, None, labels, table, policy, minimum, probs, fam, br)
        if label or reason in ('conflict', 'policy_disabled'):
            return label, reason, False
        return gate('rescue_only', easy, gemma_lookup(), labels, table, policy, minimum, probs, fam, br)
    return gate(mode, easy, gemma_lookup() if mode != 'easy' else None, labels, table, policy, minimum, probs, fam, br)


# ---- retake replies (F5): identity only from adjacent tokens inside one line; any disagreement drops the field ----

AMD_FAMILY = re.compile(r'RYZEN\s*([3579])(?:\s*PRO)?\s+\d{4}')
AMD_FAMILY_SHORT = re.compile(r'^\s*(?:AMD\s+)?RYZEN\s*([3579])\s*$')
INTEL_FAMILY = [re.compile(r'(?<![A-Z0-9])I([3579])-\d{4,5}'), re.compile(r'CORE\s*(?:\(TM\)|TM|™)?\s*I([3579])(?![0-9])')]
ULTRA_FAMILY = re.compile(r'ULTRA\s*([579])(?![0-9])')
AMD_SERIES = re.compile(r'(\d{4})\s*(?:SERIES|系列)\s*(?:PROCESSOR|处理器|處理器)')
AMD_GEN = re.compile(r'(\d)(?:ST|ND|RD|TH)\s*GEN\s*PROCESSOR')
INTEL_GEN = re.compile(r'^\s*(1[2-4])TH\s*GEN\s*$')


def line_identity(text):
    t = str(text).upper().strip()
    out = {}
    if re.search(r'\bAMD\b|RYZEN', t):
        out['brand'] = 'AMD'
    if re.search(r'INTEL|CORE\s*ULTRA|(?<![A-Z0-9])I[3579]-\d{4}', t):
        out['brand'] = 'Intel' if 'brand' not in out else 'conflict'
    m = AMD_FAMILY.search(t) or AMD_FAMILY_SHORT.search(t)
    if m:
        out['family'] = f'Ryzen {m.group(1)}'
    for pattern in INTEL_FAMILY:
        m = pattern.search(t)
        if m:
            out['family'] = f'Core i{m.group(1)}'
    m = ULTRA_FAMILY.search(t)
    if m and re.search(r'CORE|INTEL|^ULTRA', t):
        out['family'] = f'Core Ultra {m.group(1)}'
    m = AMD_SERIES.search(t)
    if m:
        out['amdSeries'] = f'{m.group(1)} 系列'
    m = AMD_GEN.search(t)
    if m:
        out['amdSeries'] = f'第 {m.group(1)} 代'
    m = INTEL_GEN.search(t)
    if m:
        out['intelGen'] = f'{m.group(1)} 代'
    return out


def partial_identity(easy, gemma, minimum=0.6):
    """Brand may come from either engine. Family and series must be read by EasyOCR; Gemma can only remove them
    (it has been seen writing whole invented model lines such as 'AMD Ryzen 9 5900X' on a Ryzen 5 box)."""
    sources = {'easy': [t for t, s in easy if s >= minimum], 'gemma': []}
    if valid(gemma):
        sources['gemma'] = [l['text'] for l in gemma['lines'] if l['legibility'] == 'clear' and '?' not in l['text']]
    values = {'easy': {}, 'gemma': {}}
    for source, lines in sources.items():
        for text in lines:
            for key, value in line_identity(text).items():
                values[source].setdefault(key, set()).add(value)
    merged = lambda key: values['easy'].get(key, set()) | values['gemma'].get(key, set())
    brands = merged('brand')
    if len(brands) != 1 or 'conflict' in brands:
        return {}
    brand = next(iter(brands))
    out = {'brand': brand}
    families = merged('family')
    if len(families) == 1 and values['easy'].get('family') == families:
        family = next(iter(families))
        if (brand == 'AMD') == family.startswith('Ryzen'):
            out['family'] = family
    series_key = 'amdSeries' if brand == 'AMD' else 'intelGen'
    series = merged(series_key)
    if 'family' in out and len(series) == 1 and values['easy'].get(series_key) == series:
        out['series'] = next(iter(series))
    return out


def retake_reply(reason, identity):
    if reason == 'conflict':
        return '照片中的識別資訊不一致，目前無法確認型號。請把 CPU 表面刻字與盒側貼紙分開近拍。'
    if reason == 'sku_not_supported':
        return '照片上的型號文字可讀，但目前辨識流程尚未支援此型號。可直接輸入完整型號繼續。'
    if reason == 'visual_disagrees':
        return '照片上讀得到型號文字，但本次型號核對沒有通過，暫時無法確認。請換個角度重拍晶片表面或盒側型號貼紙。'
    known = ' '.join(identity[k] for k in ('family', 'series') if k in identity) or identity.get('brand')
    prefix = f'目前只能確定是 {known}，' if known else '目前看得出是 CPU，但'
    if reason == 'text_not_clear_enough':
        return prefix + '型號文字讀取不夠清楚。請把完整型號（包含最後的字母）拍清楚，不要只拍盒子正面。'
    return prefix + '還讀不到完整型號。請拍晶片表面的刻字，或盒子側邊的型號貼紙。'
