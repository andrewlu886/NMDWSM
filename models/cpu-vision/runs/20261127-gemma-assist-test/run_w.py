# Website flow with Gemma 3 assist, reproduced offline:
#   Gemma 3 (website HARDWARE_PROMPT, temperature 0, seed 0, num_predict 160) -> analysis text
#   Recognizer(image, gemma_observation=analysis) with rule A (current) or B (official codes)
#   verified = strict (accepted) OR fused (src/services/cpu-vision.js cpuEvidence: single Gemma Model quoted in Evidence
#              + recognizer fusionEligible + a fusionEvidence region with the same model and nativeTextHeight>=16)
# Not reproduced: the Llama review / Gemma re-check loop (collaborateCpuAnalysis), so this is a lower bound for the site.
import sys, json, time, os, re, base64, io, urllib.request
sys.path.insert(0, 'C:/Users/leo20/Documents/GitHub/NMDWSM/scripts/cpu_vision')
import torch; torch.set_num_threads(4)
from PIL import Image, ImageOps
import common, text_v3

RUN = os.path.dirname(os.path.abspath(__file__))
PROMPT = ('Inspect this computer hardware photo. Return only four lines: Category: CPU|graphics card|motherboard|memory|unknown, '
          'Model: full visible model ONLY (no serial number) or unknown, Evidence: transcribe the complete printed model line '
          'including all digits and suffixes, Confidence: high|low. For a CPU with its box, use the clearest complete model label '
          'on either item. If two different complete models are readable, list both separated by /. Series names alone are '
          'insufficient. Never infer a model from appearance or invent missing text.')
table = text_v3.load_official('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json')
original = common.decide


def decide_b(*a, **k):
    r = text_v3.decide_v3(a[0], a[1], a[2], a[3], table, *(a[4:]), **k)
    r['textVerified'] = r['fusionEligible'] = r['accepted']
    return r


def cpu_model(v):
    t = re.sub('[\u00ae\u2122"\u300c\u300d]', '', str(v or ''))
    t = re.sub(r'\((?:R|TM)\)', ' ', t, flags=re.I)
    t = re.sub(r'\s+', ' ', t).strip()
    t = re.sub(r'^(?:Intel\s+)?(?:Core\s+)?(i[3579])\s+\1(?=[- ])', r'\1', t, flags=re.I)
    m = re.match(r'^(?:Intel\s+)?(?:Core\s+)?(i[3579])\s*[- ]?\s*(\d{4,5})(KF|KS|K|F|T|S)?$', t, re.I)
    if m:
        return f'{m[1].lower()}-{m[2]}{(m[3] or "").upper()}'
    m = re.match(r'^(?:AMD\s+)?(?:Ryzen\s*|R)([3579])\s*[- ]?\s*(\d{4,5})(X3D|XT|GT|X|G|F)?(?:\s*[- ]?\s*(PRO))?$', t, re.I)
    if m:
        return f'Ryzen {m[1]} {m[2]}{(m[3] or "").upper()}' + (' PRO' if m[4] else '')
    m = re.match(r'^(?:Intel\s+)?(?:Core\s+)?Ultra\s+([579])\s+(\d{3})(KF|K|F)?(?:\s+(Plus))?$', t, re.I)
    return (f'Ultra {m[1]} {m[2]}{(m[3] or "").upper()}' + (' Plus' if m[4] else '')) if m else None


def quotes(analysis, model):
    q = re.search(r'(?:^|\n)\s*Evidence\s*:\s*([\s\S]*?)(?=\n\s*(?:Confidence|Category|Model)\s*:|$)', analysis, re.I)
    q = re.sub(r'\((?:R|TM)\)', ' ', re.sub('[\u00ae\u2122]', '', q[1] if q else ''), flags=re.I)
    for form in (model, re.sub(r'^(Ryzen [3579]) (.+) PRO$', r'\1 PRO \2', model)):
        pat = r'[\s_-]*'.join(re.findall(r'[a-z]+|\d+', form, re.I))
        if re.search(r'(?<![A-Z0-9])' + pat + r'(?![A-Z0-9]|\s*(?:KF|KS|K|F|T|S|GT|XT|X3D|X|G|PRO|PLUS)\b)', q, re.I):
            return True
    return False


def website_verdict(analysis, res):
    field = re.search(r'(?:^|\n)\s*Model\s*:\s*([^\n]+)', analysis, re.I)
    parts = re.split('\\s*(?:/|,|;|\u3001|\u6216|\\band\\b|\\bor\\b)\\s*', field[1] if field else '', flags=re.I)
    gm = list(dict.fromkeys(filter(None, (cpu_model(x) for x in parts))))
    g = gm[0] if len(gm) == 1 else None
    ev = res.get('evidence') or []
    strict = cpu_model(res.get('model')) if res.get('accepted') and res.get('textVerified') and ev else None
    fused = None
    if (not strict and ev and g and quotes(analysis, g) and res.get('fusionEligible') is True and
            any(cpu_model(r['model']) == g and r['nativeTextHeight'] >= 16 for r in res.get('fusionEvidence') or [])):
        fused = g
    return strict or fused, ('strict' if strict else 'fused' if fused else None), g


def gemma(img):
    b = io.BytesIO(); x = img.copy(); x.thumbnail((1280, 1280)); x.save(b, 'JPEG', quality=92)
    body = {'model': 'gemma3:4b', 'stream': False, 'keep_alive': '10m',
            'options': {'temperature': 0, 'seed': 0, 'num_predict': 160},
            'messages': [{'role': 'user', 'content': PROMPT, 'images': [base64.b64encode(b.getvalue()).decode()]}]}
    req = urllib.request.Request('http://127.0.0.1:11434/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.loads(r.read())['message']['content'].strip()
    except Exception as e:
        return f'ERROR {e}'


def canon_label(label):
    return cpu_model(common.canonical(label)) or common.canonical(label)


if __name__ == '__main__':
    plan = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261126-12100-fix/split-plan.json', encoding='utf-8'))
    items = [{'set': 'fixedComparisonTest', 'path': r['path'], 'label': r['label'], 'sha256': r['sha256'], 'class': 'test'}
             for r in plan['rows'] if r.get('split') == 'test' and r['origin'] == 'old' and not r.get('libraryReference')]
    blind = json.load(open('C:/Users/leo20/Documents/GitHub/NMDWSM/models/cpu-vision/runs/20261127-blind-test/blind-set-frozen.json', encoding='utf-8'))['items']
    items += [{'set': 'blind', 'path': x['path'], 'label': x['label'], 'sha256': x['sha256'], 'class': x['blindClass']} for x in blind]
    cache_p = os.path.join(RUN, 'gemma-analysis-cache.json')
    cache = json.load(open(cache_p, encoding='utf-8')) if os.path.exists(cache_p) else {}
    rec_ = common.Recognizer(); out = []
    for i, it in enumerate(items):
        with Image.open(it['path']) as im:
            im = ImageOps.exif_transpose(im).convert('RGB')
        if it['sha256'] not in cache:
            cache[it['sha256']] = gemma(im)
        analysis = cache[it['sha256']]
        is_cpu = bool(re.search(r'(?:^|\n)\s*Category\s*:\s*(?:CPU|processor|central processing unit)\b', analysis, re.I))
        row = dict(it, analysis=analysis[:400], truth=canon_label(it['label']), gemmaSaysCpu=is_cpu)
        for arm, fn in (('W_B_gemma', decide_b),):
            common.decide = fn
            t = time.monotonic()
            res = rec_.recognize(im.copy(), analysis[:2000] if is_cpu else '')
            verified, method, g = website_verdict(analysis, res) if is_cpu else (None, None, None)
            row[arm] = {'model': verified, 'method': method, 'gemmaModel': g, 'seconds': round(time.monotonic() - t, 2)}
        common.decide = original
        out.append(row)
        if i % 25 == 0:
            print(f'{i}/{len(items)}', flush=True)
            json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(cache, open(cache_p, 'w', encoding='utf-8'), ensure_ascii=False)
    json.dump(out, open(os.path.join(RUN, 'w-results.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('done', len(out))
