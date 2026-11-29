"""Append two user-provided PTT photographs to the existing pending review only."""
from pathlib import Path
from datetime import datetime, timezone
import copy
import hashlib
import json
import re
import shutil
import numpy as np
from PIL import Image, ImageOps

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[1]
DATA = Path('C:/Users/leo20/Desktop/cpu\u8a13\u7df4')
PENDING = DATA / '_\u5f85\u5be9_FB' / 'i9-13900KF'
REQUEST = OUT / 'review-request.json'
TEMP = Path('C:/Users/leo20/AppData/Local/Temp')
INPUTS = [
    (9, 'codex-clipboard-27319d36-cdae-4044-9ab3-1fd81567dabb.png',
     'https://www.ptt.cc/bbs/HardwareSale/M.1792068248.A.8EA.html', 'X310K988', '\u6563\u7247'),
    (10, 'codex-clipboard-8a5c74e3-83aa-445b-906a-334e6c0dd18a.png',
     'https://www.ptt.cc/bbs/HardwareSale/M.1773272925.A.D03.html', 'L324E903', '\u76d2\u88dd\u958b\u7a97\uff0f\u5f85\u5b9a'),
]

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def save_new(p, x):
    with p.open('x', encoding='utf-8') as f:
        json.dump(x, f, ensure_ascii=False, indent=2)
        f.write('\n')

def fp(p):
    with Image.open(p) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        g = np.asarray(im.resize((9, 8)).convert('L'))
        dh = sum(int(x) << i for i, x in enumerate((g[:, 1:] > g[:, :-1]).flatten()))
        return {'path': str(p), 'sha256': sha(p),
                'pixelHash': hashlib.sha256(im.tobytes() + str(im.size).encode()).hexdigest(),
                'dhash': str(dh), 'dhashHex': format(dh, '016x'),
                'width': im.width, 'height': im.height}, np.asarray(im.resize((24, 24)), dtype=np.uint8)

def matches(candidate, references):
    h, thumb = candidate
    found = []
    for other, other_thumb in references:
        dist = (int(h['dhash']) ^ int(other['dhash'])).bit_count()
        same_sha = h['sha256'] == other['sha256']
        same_pixels = h['pixelHash'] == other['pixelHash']
        mae = float(np.abs(thumb.astype(np.int16) - other_thumb.astype(np.int16)).mean()) if dist <= 8 else None
        if same_sha or same_pixels or (dist <= 8 and mae < 18):
            found.append({'path': other['path'], 'shaMatch': same_sha, 'pixelMatch': same_pixels,
                          'dhashDistance': dist, 'mae24': mae})
    return found

def norm(s):
    return re.sub('[^A-Z0-9]', '', s.upper())

before_bytes = REQUEST.read_bytes()
request = read(REQUEST)
before_rows = copy.deepcopy(request['rows'])
assert len(before_rows) == 8
protected = {str(p): sha(p) for p in OUT.iterdir() if p.is_file() and p != REQUEST}
base = read(OUT / 'baseline-fingerprints.json')
assert len(base) == 1502
current = {str(p.resolve()).lower() for p in DATA.rglob('*') if p.is_file()
           and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
           and not p.relative_to(DATA).parts[0].startswith('_')}
assert current == {str(Path(r['path']).resolve()).lower() for r in base}
assert all(sha(Path(r['path'])) == r['sha256'] for r in base)
cache = REPO / '.cache/cpu-topup2-20261122'
cached_rows = read(cache / 'baseline.json')
cached_array = np.load(cache / 'baseline-fingerprints.npz', allow_pickle=False)['thumbs']
assert cached_array.shape == (1486, 24, 24, 3)
cached = {r['sha256']: (r, cached_array[i]) for i, r in enumerate(cached_rows)}
references = []
reused = 0
for r in base:
    if r['sha256'] in cached:
        old, thumb = cached[r['sha256']]
        assert old['pixelHash'] == r['pixelHash'] and str(old['dhash']) == str(r['dhash'])
        references.append((r, thumb))
        reused += 1
    else:
        h, thumb = fp(Path(r['path']))
        assert all(h[k] == r[k] for k in ['sha256', 'pixelHash', 'dhash'])
        references.append((h, thumb))
batch_refs = [fp(Path(r['originalPath'])) for r in before_rows]
derived_refs = [fp(Path(d['path'])) for r in before_rows for d in r.get('derivedImages', [])]
known = read(OUT / 'claude-review-v5.json')['rows']
identity_paths = [Path(x['path']) for x in read(OUT / 'attachment-08-audit.json')['fpoAudit']['historicalArtifactsChecked']]
identity_texts = [(p, norm(p.read_text(encoding='utf-8-sig'))) for p in identity_paths]
audit_rows = []
for number, name, url, fpo, kind in INPUTS:
    original = TEMP / name
    h, thumb = fp(original)
    subfolder = PENDING / '\u6563\u7247' if number == 9 else PENDING
    dest = subfolder / ('user_20261123_13900kf_%02d_%s_original.png' % (number, h['sha256'][:10]))
    assert DATA.resolve() in dest.resolve().parents and not dest.exists()
    subfolder.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(original, dest)
    assert sha(dest) == h['sha256']
    old_matches = matches((h, thumb), references)
    batch_matches = matches((h, thumb), batch_refs)
    derived_matches = matches((h, thumb), derived_refs)
    historical_fpo = [{'artifact': str(p), 'fpo': fpo} for p, text in identity_texts if fpo in text]
    batch_fpo = [r['attachmentNumber'] for r in known
                 if r.get('claudeReading', {}).get('fpo') == fpo or r.get('codexPreliminaryFpo') == fpo]
    entity = next((r['entityGroup'] for r in before_rows if r.get('codexPreliminaryFpo') == fpo and r.get('entityGroup')),
                  'user13900kf-%02d:%s' % (number, fpo))
    row = {'id': 'user13900kf-%02d' % number, 'attachmentNumber': number,
           'targetModel': 'i9-13900KF', 'kind': kind,
           'originalPath': str(original), 'reviewPath': str(dest), 'stagedPath': str(dest),
           'originalBytesUnmodified': True,
           'originalBytesUnmodifiedMeaning': 'User attachment bytes preserved; acquisition method from source website not explicitly confirmed.',
           **{k: v for k, v in h.items() if k != 'path'},
           'codexPreliminaryReading': 'i9-13900KF / SRMBJ / ' + fpo, 'codexPreliminaryFpo': fpo,
           'readingStatus': 'pending independent Claude original-image review',
           'privacyStatus': 'no-obvious-face-name-phone-address-account-in-image',
           'postUrl': url, 'postDate': None, 'sourceType': 'user-supplied PTT HardwareSale link',
           'sourceStatus': 'URL supplied; attachment mapping inferred from order; webpage could not be retrieved',
           'sourceDownloadedOriginalConfirmedByUser': False, 'mappingExplicitlyConfirmedByUser': False,
           'imageToPageMatchVerified': False,
           'existingImageMatches': old_matches, 'withinBatchImageMatches': batch_matches,
           'existingDerivedImageMatches': derived_matches, 'historicalIdentityMatches': historical_fpo,
           'withinBatchFpoMatches': batch_fpo, 'entityGroup': entity,
           'countsAsNewIndependentCpu': False if batch_fpo else None,
           'identityCheckLimit': 'FPO is a batch identifier. Same FPO is conservatively grouped per user rule; it is not proof of an identical physical CPU. Historical readings are incomplete.',
           'independentUnitVerified': False, 'formallyIncludable': False,
           'claudeReviewStatus': 'pending', 'claudeVerdict': None, 'trainable': False, 'split': None}
    request['rows'].append(row)
    audit_rows.append(row)
    known.append(row)
    batch_refs.append((h, thumb))

assert request['rows'][:8] == before_rows
request.update({'attachments': 10, 'uniqueInputSha256': len({r['sha256'] for r in request['rows']}),
                'uniqueStagedImages': len({r['stagedPath'] for r in request['rows'] if r.get('stagedPath')}),
                'updatedUtc': datetime.now(timezone.utc).isoformat()})
request['stagedFilesIncludingDerived'] = request['uniqueStagedImages'] + request.get('derivedImageCount', 0)
with (OUT / 'review-request-before-09-10-20261123.json').open('xb') as f:
    f.write(before_bytes)
save_new(OUT / 'attachments-09-10-audit.json', {
    'existingCount': 1502, 'priorBatchCount': 8, 'priorDerivedCount': len(derived_refs),
    'cachedThumbsReusedAfterSourceSHAAndFingerprintChecks': reused,
    'cacheNpzSha256': sha(cache / 'baseline-fingerprints.npz'),
    'threshold': {'dhashMax': 8, 'mae24LessThan': 18},
    'sourceAccess': ['first PTT page returned HTTP429; no retry', 'second page unavailable; no bypass'],
    'rows': audit_rows})
save_new(PENDING / 'source_20261123_user13900kf_09_10_pending.json', audit_rows)
with REQUEST.open('w', encoding='utf-8') as f:
    json.dump(request, f, ensure_ascii=False, indent=2)
    f.write('\n')
assert read(REQUEST)['rows'][:8] == before_rows
assert all(sha(Path(p)) == expected for p, expected in protected.items())
assert all(sha(Path(r['path'])) == r['sha256'] for r in base)
save_new(OUT / 'attachments-09-10-verification.json', {
    'baselineImagesUnchanged': 1502, 'previousEightRowsUnchanged': True,
    'preExistingReportsUnchangedExceptRequestAppend': True, 'newOriginalFiles': 2,
    'newCrops': 0, 'formalDatasetAdmissions': 0, 'trainingStarted': False,
    'packagesInstalled': False, 'commitOrPushPerformed': False, 'sellerNamesRecorded': False})
print(json.dumps([{'number': r['attachmentNumber'], 'path': r['reviewPath'],
                   'dimensions': [r['width'], r['height']], 'sha256': r['sha256'],
                   'imageMatches': r['existingImageMatches'] + r['withinBatchImageMatches'] + r['existingDerivedImageMatches'],
                   'historicalFpoMatches': r['historicalIdentityMatches'],
                   'batchFpoMatches': r['withinBatchFpoMatches'], 'entityGroup': r['entityGroup']}
                  for r in audit_rows], ensure_ascii=True, indent=2))
