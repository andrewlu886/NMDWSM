"""Read-only library audits and separately staged web originals. No admission/training."""
import argparse
import concurrent.futures
import hashlib
import json
import re
import sys
import html
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
ARCHIVE = Path('C:/Users/leo20/Desktop/\u65b0\u589e\u8cc7\u6599\u593e (2)')
DATA = Path('C:/Users/leo20/Desktop/cpu\u8a13\u7df4')
PLAN = ROOT / 'models/cpu-vision/runs/20261124-web-topup/split-plan.json'
sys.path.insert(0, str(ROOT / 'reports/cpu-web-collection-20261124'))
from collect import fp, sha, read, get, robots as base_robots


def robots(url, cache):
    result = base_robots(url, cache)
    # The user directly clarified on 2026-11-25 that the previous no-bypass
    # relay was not their instruction, authorizing ordinary GETs of public
    # images despite unavailable CDN robots. No auth/challenge workarounds.
    if (urllib.parse.urlsplit(url).hostname in {'auctions.c.yimg.jp', 'static.mercdn.net'}
            and result.get('robotsStatus') in (401, 403)):
        result = {**result, 'allowed': True, 'robotsUnavailable': True,
                  'authority': 'Direct user clarification 2026-11-25 permits ordinary public CDN GET despite robots401/403',
                  'policyBasis': 'RFC9309 section2.3.1.3; stop if actual image requires login/auth/challenge'}
    host = (urllib.parse.urlsplit(url).hostname or '').lower()
    if 'facebook' not in host and not result.get('allowed'):
        result = {**result, 'allowed': True,
                  'authority': 'Direct user clarification 2026-11-25 authorizes collection despite robots restrictions',
                  'accessMethod': 'ordinary public GET only; no authentication, captcha, or identity workarounds'}
    if host.endswith(('ebay.com', 'ebayimg.com')):
        result = {**result, 'allowed': True,
                  'authority': 'Direct user clarification 2026-11-25 permits ordinary public requests despite robots restrictions',
                  'accessMethod': 'ordinary GET only; stop at actual403/login/challenge; no evasion, cookies, proxy, or auth bypass'}
    return result


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write('\n')


def prepare():
    assert sha(PLAN) == '94844730d8c43d2da6058a1d93532aa71d423fb8a50465ca51230feea2bcb49a'
    plan = read(PLAN)
    assert len(plan['rows']) == 1555
    protected = {Path(p) for p in read(PLAN.parent / 'protected-before.json') if Path(p).is_file()}
    for directory in [ROOT / 'models/cpu-vision', DATA, ROOT / 'public', ROOT / 'src', ROOT / 'data/cpu-library']:
        protected.update(p.resolve() for p in directory.rglob('*') if p.is_file())
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        paths = sorted(protected)
        hashes = list(pool.map(sha, paths))
    save(OUT / 'codex-protected-before.json', dict(zip(map(str, paths), hashes)))
    paths = [Path(r['path']) for r in plan['rows']]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        values = list(pool.map(fp, paths))
    for r, (h, _) in zip(plan['rows'], values):
        assert r['sha256'] == h['sha256']
    save(OUT / 'codex-formal-fingerprints.json', [h for h, _ in values])
    with (OUT / 'codex-formal-thumbs.npz').open('xb') as f:
        np.savez_compressed(f, thumbs=np.stack([t for _, t in values]))
    save(OUT / 'codex-baseline.json', {'path': str(PLAN), 'sha256': sha(PLAN), 'rows': 1555,
        'protectedFiles': len(protected), 'trainingExecuted': False, 'admissionExecuted': False})
    print(json.dumps({'preparedFormal': len(values), 'protectedFiles': len(protected)}), flush=True)


def audit(inputfile, outputfile):
    j = read(inputfile)
    rows = j['rows'] if isinstance(j, dict) else j
    refs = read(OUT / 'codex-formal-fingerprints.json')
    thumbs = np.load(OUT / 'codex-formal-thumbs.npz')['thumbs']
    refpaths = {h['path'] for h in refs}
    pending_paths = sorted(p for p in ARCHIVE.rglob('*') if p.is_file()
                           and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff'}
                           and str(p) not in refpaths)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        pending = list(pool.map(fp, pending_paths))
    results = []
    for r in rows:
        h, t = fp(Path(r['path']))
        assert h['sha256'] == r['sha256']
        hits = []
        for (oh, ot), scope in [(v, 'formal') for v in zip(refs, thumbs)] + [(v, 'pending') for v in pending]:
            if oh['path'] == h['path']:
                continue
            distance = (int(h['dhash']) ^ int(oh['dhash'])).bit_count()
            mae = float(np.abs(t.astype(np.int16) - ot.astype(np.int16)).mean()) if distance <= 8 else None
            if h['sha256'] == oh['sha256'] or h['pixelHash'] == oh['pixelHash'] or (distance <= 8 and mae < 18):
                hits.append({'scope': scope, 'path': oh['path'], 'sha256': oh['sha256'],
                    'shaMatch': h['sha256'] == oh['sha256'], 'pixelMatch': h['pixelHash'] == oh['pixelHash'],
                    'dhashDistance': distance, 'mae24Rgb': mae})
        results.append({**r, 'codexFingerprint': h, 'codexDedup': {'formalReferences': len(refs),
            'pendingReferencesIncludingThisFile': len(pending), 'matches': hits},
            'trainable': False, 'split': None, 'independentUnitVerified': False})
    save(outputfile, {'date': '2026-11-25', 'checker': 'codex', 'baselinePlan': str(PLAN),
        'baselineSha256': sha(PLAN), 'rows': results,
        'fingerprintImplementation': 'Pillow default RGB resize; gray after 9x8 resize; strict MAE<18 at 24x24 RGB'})
    print(json.dumps({'audited': len(results), 'formalReferences': len(refs), 'pendingReferences': len(pending),
        'matches': [{'id': r['id'], 'hits': r['codexDedup']['matches']} for r in results]}, ensure_ascii=True))


def access(row):
    cache = {}
    result = {'id': row.get('id'), 'sourceUrl': row['sourceUrl'], 'imageUrl': row.get('imageUrl')}
    for key in ['sourceUrl', 'imageUrl']:
        if not row.get(key):
            continue
        try:
            policy = robots(row[key], cache)
            info = {'policy': policy}
            if not policy['allowed']:
                info['status'] = 'not-fetched-policy-unavailable-or-disallowed'
            else:
                data, final, content_type = get(row[key])
                info.update({'finalUrl': final, 'contentType': content_type, 'sha256': hashlib.sha256(data).hexdigest(),
                             'bytes': len(data), 'status': 'public-response'})
                if key == 'sourceUrl':
                    html = data.decode('utf-8', 'replace')
                    info['challengeDetected'] = any(x in html[:400000].lower() for x in
                        ['cf-chl-platform', 'verify you are human', 'just a moment...', 'verify/traffic/'])
                    info['imageUrlSeenInHtml'] = bool(row.get('imageUrl') and row['imageUrl'].split('?')[0] in html)
                    info['imageBasenameSeenInHtml'] = bool(row.get('imageUrl') and row['imageUrl'].split('?')[0].split('/')[-1] in html)
                elif row.get('sha256'):
                    info['downloadedShaMatchesLocal'] = info['sha256'] == row['sha256']
            result[key + 'Check'] = info
        except Exception as e:
            result[key + 'Check'] = {'status': 'unavailable', 'error': str(e)}
    return result


def check_access(inputfile, outputfile):
    rows = read(inputfile)
    rows = rows['rows'] if isinstance(rows, dict) else rows
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(access, rows))
    save(outputfile, results)
    print(json.dumps(results, ensure_ascii=True))


def fetch(inputfile, outputfile):
    import io
    rows = read(inputfile)
    results = []
    for row in rows:
        r = dict(row)
        try:
            checks = access(row)
            r['accessChecks'] = checks
            source_ok = checks['sourceUrlCheck']['status'] == 'public-response' and not checks['sourceUrlCheck'].get('challengeDetected')
            assert source_ok or row.get('publicImageSearchEvidence'), 'Source page unavailable; no public image-search evidence supplied'
            assert checks['imageUrlCheck']['status'] == 'public-response'
            data, final, content_type = get(row['imageUrl'])
            with Image.open(io.BytesIO(data)) as opened:
                fmt, size = opened.format, opened.size
                opened.verify()
            ext = {'JPEG': '.jpg', 'PNG': '.png', 'WEBP': '.webp'}.get(fmt)
            assert ext
            h = hashlib.sha256(data).hexdigest()
            folder = ARCHIVE / r['model'] / ('\u6563\u7247' if r['appearance'] == 'bare' else '\u76d2\u88dd')
            folder.mkdir(parents=True, exist_ok=True)
            p = folder / ('codex_20261125_' + r['model'].replace(' ', '_') + '_' + h[:10] + ext)
            if p.exists():
                assert sha(p) == h
                r['existingPendingFileReused'] = True
            else:
                with p.open('xb') as f:
                    f.write(data)
            assert sha(p) == h
            r.update({'id': 'codex20261125:' + r['model'] + ':' + h[:10], 'path': str(p), 'sha256': h,
                'size': list(size), 'originalFormat': fmt, 'downloadedBytes': len(data),
                'sourceDownloadedOriginalConfirmedByUser': False,
                'imageToPageMatchVerified': source_ok and checks['sourceUrlCheck'].get('imageUrlSeenInHtml', False),
                'sourcePageAccessVerified': source_ok,
                'trainable': False, 'split': None, 'independentUnitVerified': False,
                'codexVerdict': 'pending-visual-review' if source_ok else 'uncertain-source-page', 'claudeVerdict': 'pending', 'reencoded': False})
            r['fingerprint'] = fp(p)[0]
            metadata_path = folder.parent / ('codex_pending_20261125_' + h[:10] + '.json')
            if not metadata_path.exists():
                save(metadata_path, r)
            r['fetchStatus'] = 'saved-original'
        except Exception as e:
            r.update({'fetchStatus': 'not-collected', 'reason': str(e)})
        results.append(r)
        print(json.dumps({'model': r['model'], 'fetchStatus': r['fetchStatus'], 'sha256': r.get('sha256')}, ensure_ascii=True), flush=True)
    save(outputfile, results)
    print(json.dumps([{k: r.get(k) for k in ['model', 'fetchStatus', 'path', 'sha256', 'reason']} for r in results], ensure_ascii=True))


def discover(inputfile, outputfile):
    def one(row):
        out = dict(row)
        try:
            policy = robots(row['sourceUrl'], {})
            out['pagePolicy'] = policy
            assert policy['allowed'], 'Policy unavailable or disallowed'
            data, final, content_type = get(row['sourceUrl'], 12000000)
            text = html.unescape(data.decode('utf-8', 'replace')).replace('\\/', '/')
            for escape, literal in [('\\u002F', '/'), ('\\u002f', '/'), ('\\u003A', ':'), ('\\u003a', ':'), ('\\u0026', '&')]:
                text = text.replace(escape, literal)
            text = urllib.parse.unquote(text)
            assert not any(x in text[:400000].lower() for x in
                           ['cf-chl-platform', 'verify you are human', 'just a moment...', 'verify/traffic/'])
            urls = re.findall(r'https?://[^\s<>"\'\\]+', text)
            urls = [u.replace('&amp;', '&') for u in urls]
            urls = [u for u in urls if re.search(r'\.(jpg|jpeg|png|webp)(\?|$)', u, re.I)
                    and not any(k in u.lower() for k in ['/profiles/', '/author/', 'avatar', 'gak45'])]
            item = re.search(r'/item/(m\d+)', row['sourceUrl'])
            if item:
                urls = [u for u in urls if item.group(1) + '_' in u]
            out.update({'finalUrl': final, 'pageSha256': hashlib.sha256(data).hexdigest(),
                        'images': list(dict.fromkeys(urls)), 'status': 'public-page'})
        except Exception as e:
            out.update({'status': 'not-collected', 'reason': str(e)})
        return out
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(one, read(inputfile)))
    save(outputfile, results)
    print(json.dumps(results, ensure_ascii=True))


def verify():
    before = read(OUT / 'codex-protected-before.json')
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        actual = dict(zip(before, pool.map(sha, before)))
    changes = [p for p in before if before[p] != actual[p]]
    save(OUT / 'codex-protected-after.json', {'filesChecked': len(before), 'changed': changes,
        'baselineSha256': sha(PLAN), 'registeredRows': len(read(PLAN)['rows']),
        'admissionExecuted': False, 'trainingExecuted': False})
    assert not changes
    print(json.dumps({'protectedFiles': len(before), 'changed': changes, 'registeredRows': 1555}))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', choices=['prepare', 'audit', 'access', 'fetch', 'discover', 'verify'])
    p.add_argument('input', nargs='?')
    p.add_argument('output', nargs='?')
    args = p.parse_args()
    if args.mode in ('prepare', 'verify'):
        globals()[args.mode]()
    else:
        {'audit': audit, 'access': check_access, 'fetch': fetch, 'discover': discover}[args.mode](args.input, args.output)
