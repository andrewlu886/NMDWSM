"""Stage user-provided originals for local Claude review; never admit to training."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import re
import shutil

import numpy as np
from PIL import Image, ImageOps

REPO = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
DATA = Path('C:/Users/leo20/Desktop') / '\u0063\u0070\u0075\u8a13\u7df4'
PENDING = DATA / '_\u5f85\u5be9_FB' / 'i9-13900KF' / '\u6563\u7247'
TEMP = Path('C:/Users/leo20/AppData/Local/Temp')
NAMES = [
    'codex-clipboard-b1e9049f-7dc0-40b7-b05f-c58c8508d4df.png',
    'codex-clipboard-41ce9c4a-e1af-415d-9fec-2f43a503ea68.png',
    'codex-clipboard-ff671191-d6aa-4fb5-869f-1080d6a460e7.png',
    'codex-clipboard-af2d240d-31fb-44cc-aae5-1a7e77fe8771.png',
    'codex-clipboard-a8ae9df5-58b6-4d2f-9a54-34a173f0098a.png',
    'codex-clipboard-0f395a5a-3f3b-4ecc-8670-f402f1a96af2.png',
    'codex-clipboard-1610d483-b4d5-48ac-a449-86337ded5b07.png',
]
READINGS = {
    1: ('i9-13900KF SRMBJ X337K649', 'X337K649'),
    2: ('i9-13900KF SRMBJ; hardware batch line partly covered', None),
    3: ('i9-13900KF SRMBJ X310M012', 'X310M012'),
    4: ('i9-13900KF SRMBJ L324E752', 'L324E752'),
    5: ('i9-13900KF SRMBJ; batch line not reliably readable', None),
    6: ('i9-13900KF SRMBJ; batch line not reliably readable', None),
    7: ('i9-13900KF SRMBJ X233K697', 'X233K697'),
}


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def save_new(p, value):
    with p.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def fingerprints(p):
    with Image.open(p) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        g = np.asarray(im.resize((9, 8)).convert('L'))
        bits = (g[:, 1:] > g[:, :-1]).flatten()
        dh = sum(int(x) << i for i, x in enumerate(bits))
        return {
            'path': str(p), 'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
            'pixelHash': hashlib.sha256(im.tobytes() + str(im.size).encode()).hexdigest(),
            'dhash': str(dh), 'width': im.width, 'height': im.height,
        }, np.asarray(im.resize((24, 24)), dtype=np.uint8)


def matches(h, thumb, references):
    found = []
    for ref, refthumb in references:
        dist = (int(h['dhash']) ^ int(ref['dhash'])).bit_count()
        sha_equal = h['sha256'] == ref['sha256']
        pixel_equal = h['pixelHash'] == ref['pixelHash']
        mae = float(np.abs(thumb.astype(np.int16) - refthumb.astype(np.int16)).mean()) if dist <= 8 else None
        if sha_equal or pixel_equal or (dist <= 8 and mae < 18):
            found.append({'path': ref['path'], 'sha256': ref['sha256'],
                          'shaMatch': sha_equal, 'pixelMatch': pixel_equal,
                          'dhashDistance': dist, 'mae24': mae})
    return found


assert DATA.resolve() in PENDING.resolve().parents
assert not (OUT / 'review-request.json').exists(), 'Never overwrite an existing review batch'
baseline = []
extensions = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
for path in sorted(DATA.rglob('*')):
    if path.is_file() and path.suffix.lower() in extensions:
        relative = path.relative_to(DATA)
        if relative.parts[0].startswith('_'):
            continue
        fp, thumb = fingerprints(path)
        fp['relative'] = relative.as_posix()
        fp['model'] = relative.parts[0]
        baseline.append((fp, thumb))
save_new(OUT / 'baseline-fingerprints.json', [x[0] for x in baseline])

linked_texts = read(REPO / '.cache/cpu-topup2-20261122/existing-identity-text.json')
model_texts = {p: values for p, values in linked_texts.items() if p.replace('\\', '/').startswith('i9-13900KF/')}
for path in [
    REPO / 'models/cpu-vision/runs/20261122-topup2-website/source-manifest.json',
    REPO / 'models/cpu-vision/runs/20261122-topup2-website/manifest-batch2-claude.json',
]:
    for row in read(path):
        if row.get('model', row.get('label')) == 'i9-13900KF':
            key = str(row.get('file', row.get('image', row.get('path', '')))).replace('\\', '/')
            if key:
                model_texts.setdefault(key, []).append(json.dumps(row, ensure_ascii=False))

rows = []
previous = []
staged_by_sha = {}
for number, name in enumerate(NAMES, 1):
    original = TEMP / name
    h, thumb = fingerprints(original)
    existing_matches = matches(h, thumb, baseline)
    batch_matches = matches(h, thumb, previous)
    reading, fpo = READINGS[number]
    identity_matches = []
    if fpo:
        for path, values in model_texts.items():
            if any(fpo in re.sub('[^A-Z0-9]', '', value.upper()) for value in values):
                identity_matches.append({'path': path, 'matchedFpo': fpo, 'evidence': 'linked historical text; Claude must verify original'})
    privacy_blocked = number == 2
    staged = None
    if not privacy_blocked:
        if h['sha256'] in staged_by_sha:
            staged = staged_by_sha[h['sha256']]
        else:
            PENDING.mkdir(parents=True, exist_ok=True)
            dest = PENDING / ('user_20261122_13900kf_%02d_%s.png' % (number, h['sha256'][:10]))
            assert DATA.resolve() in dest.resolve().parents
            assert not dest.exists(), 'Never overwrite a dataset or pending file'
            shutil.copyfile(original, dest)
            assert hashlib.sha256(dest.read_bytes()).hexdigest() == h['sha256']
            staged = str(dest)
            staged_by_sha[h['sha256']] = staged
    rows.append({
        'id': 'user13900kf-%02d' % number, 'attachmentNumber': number,
        'targetModel': 'i9-13900KF', 'kind': '\u6563\u7247',
        'originalPath': str(original), 'reviewPath': staged or str(original),
        'stagedPath': staged, 'originalBytesUnmodified': True,
        'sha256': h['sha256'], 'pixelHash': h['pixelHash'], 'dhash': h['dhash'],
        'width': h['width'], 'height': h['height'],
        'codexPreliminaryReading': reading, 'codexPreliminaryFpo': fpo,
        'readingStatus': 'preliminary; independent Claude original-image review required',
        'privacyStatus': 'blocked-possible-account-watermark' if privacy_blocked else 'no-obvious-personal-data-in-original',
        'privacyNote': 'Do not copy into dataset; examine original locally only to confirm rejection. Do not transcribe account watermark.' if privacy_blocked else None,
        'existingImageMatches': existing_matches, 'withinBatchImageMatches': batch_matches,
        'historicalIdentityMatches': identity_matches,
        'identityCheckLimit': 'Historical FPO/serial readings are incomplete. No match is not proof of a new physical CPU. Missing FPO requires Claude decision.',
        'sourceType': 'user-uploaded-original-file; original website not yet supplied',
        'postUrl': None, 'postDate': None, 'sourceStatus': 'pending-user-source-url',
        'claudeReviewStatus': 'pending', 'claudeVerdict': None,
        'trainable': False, 'split': None,
    })
    previous.append((h, thumb))

request = {
    'batch': '20261122-user-i9-13900KF', 'createdUtc': datetime.now(timezone.utc).isoformat(),
    'existingImagesCompared': len(baseline), 'attachments': len(rows),
    'uniqueInputSha256': len({x['sha256'] for x in rows}),
    'uniqueStagedImages': len(staged_by_sha),
    'privacyBlockedAttachmentNumbers': [2],
    'duplicateAttachmentNumbers': [x['attachmentNumber'] for x in rows if x['withinBatchImageMatches']],
    'officialCodeMap': str(REPO / 'models/cpu-vision/runs/20261122-train-v4/official-sku-codes.json'),
    'requestedReviewer': 'claude', 'claudeReviewStatus': 'pending',
    'rows': rows,
}
save_new(OUT / 'review-request.json', request)
save_new(PENDING / 'source_20261122_user13900kf_pending.json', rows)
before = {x[0]['path']: x[0]['sha256'] for x in baseline}
unchanged = all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == value for p, value in before.items())
save_new(OUT / 'preparation-verification.json', {
    'baselineImageCount': len(baseline), 'baselineImagesUnchanged': unchanged,
    'attachments': len(rows), 'uniqueInputImages': len({x['sha256'] for x in rows}),
    'uniqueStagedImages': len(staged_by_sha), 'formalDatasetAdditions': 0,
    'filesDeleted': [], 'modelFilesModified': [], 'trainingStarted': False,
    'sourceUrlsPending': True, 'claudeReviewStatus': 'pending',
})
assert unchanged
print(json.dumps({
    'baseline': len(baseline), 'staged': len(staged_by_sha),
    'rows': [{'number': x['attachmentNumber'], 'sha256': x['sha256'],
              'existingImageMatches': x['existingImageMatches'],
              'withinBatchImageMatches': x['withinBatchImageMatches'],
              'identityMatches': x['historicalIdentityMatches'],
              'privacyStatus': x['privacyStatus']} for x in rows],
}, ensure_ascii=True, indent=2))
