"""Experimental text reading for CPU recognition (not wired into the website).

Adds two things on top of common.text_matches/decide:
1. Second-pass OCR on upscaled crops around detected text, plus 2x2 upscaled tiles when the first pass finds no SKU text.
2. A code table (Intel S-spec / AMD OPN -> SKU). A readable code can identify the SKU; a code that disagrees with the
   printed model line makes the image unanswerable instead of picking one.
"""
import json
import re
import numpy as np
from PIL import Image, ImageOps
from common import text_matches, family, brand, canonical

SSPEC = re.compile(r'(?<![A-Z0-9])(S[RA][A-Z0-9]{3})(?![A-Z0-9])')
OPN = re.compile(r'100[\s\-_.]*0{4,}(\d{3,4})(?!\d)')


def load_codes(path):
    data = json.loads(open(path, encoding='utf-8').read())
    if 'observed' in data:  # observed-sku-codes.json: {code: {label: count}}
        return {code: next(iter(labels)) for code, labels in data['observed'].items() if len(labels) == 1}
    return {code: entry['sku'] for code, entry in data.items() if isinstance(entry, dict) and 'sku' in entry}


def read_codes(lines, codes, min_confidence):
    found = {}
    for text, score in lines:
        if score < min_confidence:
            continue
        upper = str(text).upper().replace('O', '0') if re.search(r'100', str(text)) else str(text).upper()
        for code in SSPEC.findall(upper):
            if code in codes:
                found[code] = codes[code]
        for digits in OPN.findall(upper):
            code = '100-' + digits.zfill(9)
            if code in codes:
                found[code] = codes[code]
    return found


def _ocr(reader, image):
    return [(box, text, float(score)) for box, text, score in reader.readtext(np.asarray(image), canvas_size=1600, workers=0)]


def second_pass(reader, path, first):
    """Re-read upscaled crops. `first` is the cached full-image reading: [[text, score], ...] without boxes, so the
    full image is read again here with boxes to place the crops. Returns extra [text, score] lines."""
    with Image.open(path) as opened:
        image = ImageOps.exif_transpose(opened).convert('RGB')
    image.thumbnail((1280, 1280))
    readings = _ocr(reader, image)
    w, h = image.size
    boxes = []
    for box, text, _ in readings:
        if re.search(r'\d{3}|INTEL|CORE|RYZEN|ULTRA|AMD|S[RA][A-Z0-9]', text, re.I):
            p = np.asarray(box)
            boxes.append((p[:, 0].min(), p[:, 1].min(), p[:, 0].max(), p[:, 1].max()))
    crops = []
    if boxes:
        x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
        x1 = max(b[2] for b in boxes); y1 = max(b[3] for b in boxes)
        pad = 0.15 * max(x1 - x0, y1 - y0, 40)
        crops.append((max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + pad), min(h, y1 + pad)))
    else:
        # No text found at all: the label is probably small (box window, distant shot). Try upscaled tiles.
        for gx in (0, 0.35):
            for gy in (0, 0.35):
                crops.append((gx * w, gy * h, (gx + 0.65) * w, (gy + 0.65) * h))
    extra = []
    for x0, y0, x1, y1 in crops:
        crop = image.crop((int(x0), int(y0), int(x1), int(y1)))
        scale = min(4.0, 1400 / max(crop.size))
        if scale > 1.05:
            crop = crop.resize((int(crop.width * scale), int(crop.height * scale)), Image.LANCZOS)
        extra += [[text, score] for _, text, score in _ocr(reader, crop)]
    return extra


def decide_v2(probabilities, labels, lines, policy, codes, family_probabilities=None, brand_probabilities=None):
    """Same acceptance shape as common.decide, with code evidence. Never trusts a code against the printed model."""
    order = np.argsort(probabilities)[::-1]
    candidates = [{'model': labels[i], 'score': round(float(probabilities[i]), 5)} for i in order[:5]]
    minimum = max(0.6, policy['ocrMinConfidence'])
    printed, evidence = text_matches(lines, labels, minimum)
    raw_printed, _ = text_matches(lines, labels, 0)
    coded = read_codes(lines, codes, minimum)
    code_skus = {sku for sku in coded.values() if sku in labels}
    reason = None
    if len(printed) > 1 or len(code_skus) > 1:
        reason = 'conflicting_text'
    elif printed and code_skus and printed[0] not in code_skus:
        reason = 'model_text_vs_code_conflict'
    elif raw_printed and set(raw_printed) != set(printed):
        reason = 'low_confidence_suffix'
    sku = None if reason else (printed[0] if printed else next(iter(code_skus), None))
    agreed = False
    if sku:
        agreed = sku in [c['model'] for c in candidates[:policy['topK']]]
        if family_probabilities and policy.get('allowFamily'):
            top = max(family_probabilities, key=family_probabilities.get)
            agreed = agreed or (top == family(sku) and family_probabilities[top] >= policy['familyMinProbability'])
        if brand_probabilities and policy.get('allowBrand'):
            top = max(brand_probabilities, key=brand_probabilities.get)
            agreed = agreed or (top == brand(sku) and brand_probabilities[top] >= policy['brandMinProbability'])
        # Two independent text sources (model line + official code) agreeing is stronger than visual ranking.
        agreed = agreed or (bool(printed) and bool(code_skus))
    accepted = bool(sku and agreed and policy['enabled'])
    return {'accepted': accepted, 'label': sku if accepted else None, 'model': canonical(sku) if accepted else None,
            'candidates': candidates, 'ocrModels': printed, 'codes': coded, 'evidence': evidence[:40],
            'reason': 'accepted' if accepted else reason or ('visual_disagrees' if sku else 'no_readable_sku'),
            'fusionEligible': accepted, 'families': family_probabilities or {}, 'brands': brand_probabilities or {},
            'confidence': 'medium' if accepted else 'low'}
