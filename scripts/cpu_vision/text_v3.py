"""text_v2 with the official code table (Codex msg 50). Used by common.Recognizer when models/cpu-vision/official-sku-codes.json exists.

Differences from text_v2.decide_v2:
- Every official code is checked for conflicts, including codes of SKUs outside the model's classes
  (e.g. SRL63 = i3-12100F, 100-000000010 = Threadripper-3960X). Class support is checked last.
- Parses Intel S-spec (SRxxx / SAxxx), AMD OPN (100-000000xxx, 100-100000xxx[BOX|WOF|MPK]) and old AMD part
  numbers (YD3200C5M4MFH style). OCR text is never auto-corrected beyond spacing/dashes.
"""
import json
import re
import numpy as np
from common import text_matches, family, brand, canonical

PARSERS = {
    'intel-sspec': re.compile(r'(?<![A-Z0-9])(S[RA][A-Z0-9]{3})(?![A-Z0-9])'),
    # One OCR gap is allowed inside the nine digits (e.g. '100-0000002 63'); the trailing lookahead stops a short
    # code from borrowing digits of a neighbouring number.
    'amd-opn': re.compile(r'(?<![0-9])(100[-_\s]*(?:\d{9}|' + '|'.join(rf'\d{{{k}}}\s\d{{{9 - k}}}' for k in range(1, 9))
                          + r')(?:[A-Z]{3})?)(?![0-9A-Z])'),
    'amd-part': re.compile(r'(?<![A-Z0-9])(YD\d{4}[A-Z0-9]{7,9})(?![A-Z0-9])'),
}


def load_official(path):
    data = json.loads(open(path, encoding='utf-8').read())
    return {code: entry['sku'] for code, entry in data.items()}


def read_codes(lines, table, min_confidence):
    found = {}
    for text, score in lines:
        if score < min_confidence:
            continue
        upper = str(text).upper()
        for pattern in PARSERS.values():
            for raw in pattern.findall(upper):
                code = re.sub(r'[\s_]', '', raw)
                code = re.sub(r'^100-?(\d{9})', r'100-\1', code)
                if code in table:
                    found[code] = table[code]
    return found


def parser_coverage(table):
    covered = {c for c in table if any(p.fullmatch(c) for p in PARSERS.values())}
    return {'codes': len(table), 'parsable': len(covered), 'unparsable': sorted(set(table) - covered)}


def rule_b_minimum(policy):
    return policy.get('ruleBMinConfidence', max(0.6, policy['ocrMinConfidence']))


def decide_v3(probabilities, labels, lines, policy, table, family_probabilities=None, brand_probabilities=None, gemma_model=None):
    order = np.argsort(probabilities)[::-1]
    candidates = [{'model': labels[i], 'score': round(float(probabilities[i]), 5)} for i in order[:5]]
    minimum = rule_b_minimum(policy)
    printed, evidence = text_matches(lines, labels, minimum)
    raw_printed, _ = text_matches(lines, labels, 0)
    coded = read_codes(lines, table, minimum)
    code_skus = set(coded.values())  # all official SKUs, in or out of the model's classes
    reason = None
    if len(printed) > 1 or len(code_skus) > 1:
        reason = 'conflicting_text'
    elif printed and code_skus and printed[0] not in code_skus:
        reason = 'model_text_vs_code_conflict'
    elif raw_printed and set(raw_printed) != set(printed) and not (not printed and code_skus and set(raw_printed) <= code_skus):
        # Weak model reads only block when no confident official code backs every one of them.
        reason = 'low_confidence_suffix'
    sku = None if reason else (printed[0] if printed else next(iter(code_skus), None))
    if sku and sku not in labels:
        reason, sku = 'sku_not_supported', None
    agreed = False
    if sku:
        agreed = sku in [c['model'] for c in candidates[:policy['topK']]]
        if family_probabilities and policy.get('allowFamily'):
            top = max(family_probabilities, key=family_probabilities.get)
            agreed = agreed or (top == family(sku) and family_probabilities[top] >= policy['familyMinProbability'])
        if brand_probabilities and policy.get('allowBrand'):
            top = max(brand_probabilities, key=brand_probabilities.get)
            agreed = agreed or (top == brand(sku) and brand_probabilities[top] >= policy['brandMinProbability'])
        agreed = agreed or (bool(printed) and bool(code_skus))
        # Gemma read the same complete model from the photo: a second reader, unlike the appearance classifier,
        # which rarely ranks the right SKU first on new sources. Gemma alone never establishes a model.
        agreed = agreed or (bool(policy.get('gemmaCorroborates')) and gemma_model == sku)
    accepted = bool(sku and agreed and policy['enabled'])
    return {'accepted': accepted, 'label': sku if accepted else None, 'model': canonical(sku) if accepted else None,
            'candidates': candidates, 'ocrModels': printed, 'codes': coded, 'evidence': evidence[:40],
            'reason': 'accepted' if accepted else reason or ('visual_disagrees' if sku else 'no_readable_sku'),
            'confidence': 'medium' if accepted else 'low'}
