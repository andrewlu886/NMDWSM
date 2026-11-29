"""Preserve attachment 8, make the user-requested lossless crop, and append review only."""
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
SOURCE = Path('C:/Users/leo20/AppData/Local/Temp/codex-clipboard-43d8c08a-5e31-4015-a66a-7bcd31ae9de7.png')
REQUEST = OUT / 'review-request.json'
SOURCE_URL = 'https://www.facebook.com/commerce/listing/1571142527524231'
FPO = 'L324E903'
CROP_BOX = (185, 432, 414, 667)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_new(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def fp(path):
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        g = np.asarray(im.resize((9, 8)).convert('L'))
        dh = sum(int(bit) << i for i, bit in enumerate((g[:, 1:] > g[:, :-1]).flatten()))
        result = {'path': str(path), 'sha256': sha(path),
                  'pixelHash': hashlib.sha256(im.tobytes() + str(im.size).encode()).hexdigest(),
                  'dhash': str(dh), 'dhashHex': format(dh, '016x'),
                  'width': im.width, 'height': im.height}
        return result, np.asarray(im.resize((24, 24)), dtype=np.uint8)


def compare(candidate, references):
    h, thumb = candidate
    found = []
    for other, other_thumb in references:
        dist = (int(h['dhash']) ^ int(other['dhash'])).bit_count()
        sha_equal = h['sha256'] == other['sha256']
        pixels_equal = h['pixelHash'] == other['pixelHash']
        mae = float(np.abs(thumb.astype(np.int16) - other_thumb.astype(np.int16)).mean()) if dist <= 8 else None
        if sha_equal or pixels_equal or (dist <= 8 and mae < 18):
            found.append({'path': other['path'], 'shaMatch': sha_equal, 'pixelMatch': pixels_equal,
                          'dhashDistance': dist, 'mae24': mae})
    return found


def norm(value):
    return re.sub('[^A-Z0-9]', '', value.upper())


request_bytes = REQUEST.read_bytes()
request = read(REQUEST)
original_rows = copy.deepcopy(request['rows'])
assert len(original_rows) == 7 and not any(r['attachmentNumber'] == 8 for r in original_rows)
assert DATA.resolve() in PENDING.resolve().parents
old_baseline = read(OUT / 'baseline-fingerprints.json')
old_by_path = {str(Path(r['path']).resolve()).lower(): r for r in old_baseline}
baseline_paths = [p for p in sorted(DATA.rglob('*')) if p.is_file()
                  and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}
                  and not p.relative_to(DATA).parts[0].startswith('_')]
assert len(baseline_paths) == 1502, len(baseline_paths)
assert {str(p.resolve()).lower() for p in baseline_paths} == set(old_by_path)

protected = {str(p): sha(p) for p in OUT.iterdir() if p.is_file() and p != REQUEST}
baseline = []
for p in baseline_paths:
    h, thumb = fp(p)
    assert h['sha256'] == old_by_path[str(p.resolve()).lower()]['sha256'], str(p)
    baseline.append((h, thumb))
batch = []
for row in original_rows:
    path = Path(row['originalPath'])
    h, thumb = fp(path)
    assert h['sha256'] == row['sha256']
    h['attachmentNumber'] = row['attachmentNumber']
    batch.append((h, thumb))

input_sha = sha(SOURCE)
original_dest = PENDING / ('user_20261123_13900kf_08_' + input_sha[:10] + '_original.png')
crop_dest = PENDING / ('user_20261123_13900kf_08_' + input_sha[:10] + '_cpu-crop.png')
for dest in (original_dest, crop_dest):
    assert DATA.resolve() in dest.resolve().parents
    assert not dest.exists(), 'Never overwrite an existing original or derivative'
PENDING.mkdir(parents=True, exist_ok=True)
shutil.copyfile(SOURCE, original_dest)
assert sha(original_dest) == input_sha

with Image.open(original_dest) as raw:
    normalized = ImageOps.exif_transpose(raw).convert('RGB')
    crop = normalized.crop(CROP_BOX)
    crop.save(crop_dest, format='PNG')
    with Image.open(crop_dest) as check:
        assert np.array_equal(np.asarray(check.convert('RGB')), np.asarray(normalized)[432:667, 185:414])

original_fp = fp(original_dest)
crop_fp = fp(crop_dest)
image_audit = {
    'method': 'Same implementation as prior batch. EXIF transpose in memory, RGB; SHA256(RGB bytes + str((width,height))); Pillow default resize; horizontal 9x8 luminance dHash, little-endian bit positions; MAE of 24x24 RGB uint8 arrays.',
    'threshold': {'dhashMax': 8, 'mae24LessThan': 18},
    'existingCount': len(baseline), 'batchOriginalsCount': len(batch),
    'original': {**original_fp[0], 'existingMatches': compare(original_fp, baseline),
                 'batchMatches': compare(original_fp, batch)},
    'crop': {**crop_fp[0], 'existingMatches': compare(crop_fp, baseline),
             'batchMatches': compare(crop_fp, batch)},
    'knownParentChildIdentity': 'Original and crop are one source photograph and one physical-CPU candidate regardless of fingerprint distance. Never split across datasets or count as two CPUs.',
}

identity_files = [REPO / '.cache/cpu-topup2-20261122/existing-identity-text.json',
                  REPO / '.cache/cpu-vision/ocr.json',
                  REPO / 'models/cpu-vision/runs/20261122-topup2-website/old-image-identity-ocr.json']
for run, names in {
    '20261121-newbatch67': ['legacy-train-review.json', 'legacy-valtest-review.json',
                          'legacy-train-review-revisions.json', 'legacy-valtest-review-revisions.json', 'manifest-new67.json'],
    '20261121-topup8': ['manifest-topup8-claude.json'],
    '20261122-topup2-website': ['source-manifest.json', 'manifest-batch2-claude.json', 'visual-readings.json'],
}.items():
    identity_files.extend(REPO / 'models/cpu-vision/runs' / run / name for name in names)
identity_artifacts = []
identity_matches = []
for p in identity_files:
    if not p.exists():
        continue
    text = p.read_text(encoding='utf-8-sig')
    identity_artifacts.append({'path': str(p), 'sha256': sha(p)})
    if FPO in norm(text):
        identity_matches.append({'path': str(p), 'matchedFpo': FPO, 'requiresOriginalLookup': True})
latest_claude = read(OUT / 'claude-review-v4.json')
batch_fpo_matches = [r['attachmentNumber'] for r in latest_claude['rows']
                     if FPO == r.get('claudeReading', {}).get('fpo')]
identity_audit = {'fpo': FPO, 'historicalArtifactsChecked': identity_artifacts,
                  'historicalMatches': identity_matches, 'batch1to7FpoMatches': batch_fpo_matches,
                  'status': 'no-match-in-available-readings' if not identity_matches and not batch_fpo_matches else 'match-needs-review',
                  'limitation': 'Historical FPO/serial readings are incomplete. No known match does not prove physical uniqueness. FPO is a batch identifier, not a unique CPU serial; the differing strings L324E903 and L324E752 must not be called serials or proof of a shared batch.'}

entity = 'user13900kf-08:L324E903'
derived = {
    'id': 'user13900kf-08-cpu-crop', **crop_fp[0], 'kind': '\u76d2\u88dd\u958b\u7a97\u88c1\u5207\uff0f\u5f85\u5b9a',
    'operation': 'lossless rectangular crop only', 'cropBoxXYXY': list(CROP_BOX),
    'coordinateSpace': 'EXIF-normalized original RGB pixels; right/bottom exclusive',
    'parentPath': str(original_dest), 'parentSha256': input_sha, 'entityGroup': entity,
    'userAuthorizedCrop': True, 'resized': False, 'retouched': False, 'pixelsPreservedExactly': True,
    'classificationStatus': 'pending-Claude; visible CPU crop does not prove fully exposed bare-package photograph',
    'claudeReviewStatus': 'pending', 'trainable': False, 'split': None,
}
row8 = {
    'id': 'user13900kf-08', 'attachmentNumber': 8, 'targetModel': 'i9-13900KF',
    'kind': '\u76d2\u88dd\u958b\u7a97\uff0f\u5f85\u5b9a',
    'originalPath': str(SOURCE), 'reviewPath': str(original_dest), 'stagedPath': str(original_dest),
    'originalBytesUnmodified': True,
    'originalBytesUnmodifiedMeaning': 'Attachment PNG copied byte-for-byte. User directly confirms it is the original downloaded from the supplied source page; website-byte equality not independently retrieved.',
    **{k: v for k, v in original_fp[0].items() if k != 'path'},
    'codexPreliminaryReading': 'i9-13900KF / SRMBJ / L324E903', 'codexPreliminaryFpo': FPO,
    'readingStatus': 'preliminary; Claude final original-image and crop review requested',
    'privacyStatus': 'no-obvious-face-name-phone-address-account-in-image; partial fingertip at right edge of original',
    'existingImageMatches': image_audit['original']['existingMatches'],
    'withinBatchImageMatches': image_audit['original']['batchMatches'],
    'historicalIdentityMatches': identity_matches, 'withinBatchFpoMatches': batch_fpo_matches,
    'identityCheckLimit': identity_audit['limitation'], 'independentUnitVerified': False,
    'sourceType': 'user-provided FB Marketplace original download', 'postUrl': SOURCE_URL,
    'postDate': None, 'sourceStatus': 'directly-confirmed-by-user-in-this-chat; page-not-opened',
    'mappingExplicitlyConfirmedByUser': True, 'sourceDownloadedOriginalConfirmedByUser': True,
    'imageToPageMatchVerified': False,
    'userConfirmation': '\u9019\u5f35\u662f\u6211\u81ea\u5df1\u5f9e\u90a3\u500b\u5546\u54c1\u9801\u4e0b\u8f09\u7684\u539f\u5716\u3002',
    'userCropInstruction': '\u6700\u5f8c\u4e00\u5f35\u5c31\u88c1\u5207\u51fa\u88f8\u7247\u7684\u90e8\u5206',
    'entityGroup': entity, 'derivedImages': [derived],
    'claudeReviewStatus': 'pending', 'claudeVerdict': None, 'formallyIncludable': False,
    'trainable': False, 'split': None,
}
request['rows'].append(row8)
request['attachments'] = 8
request['uniqueInputSha256'] = len({r['sha256'] for r in request['rows']})
request['uniqueStagedImages'] = len({r['stagedPath'] for r in request['rows'] if r.get('stagedPath')})
request['derivedImageCount'] = 1
request['stagedFilesIncludingDerived'] = request['uniqueStagedImages'] + 1
request['updatedUtc'] = datetime.now(timezone.utc).isoformat()
request['attachment08Audit'] = str(OUT / 'attachment-08-audit.json')
assert request['rows'][:7] == original_rows

backup = OUT / 'review-request-before-08-20261123.json'
with backup.open('xb') as f:
    f.write(request_bytes)
audit = {'attachmentNumber': 8, 'originalSource': str(SOURCE), 'sourceUrl': SOURCE_URL,
         'userOriginalDownloadConfirmed': True, 'imageAudit': image_audit,
         'fpoAudit': identity_audit, 'crop': derived,
         'originalRequestBackup': str(backup), 'claudeReviewStatus': 'pending',
         'formalAdmission': False, 'trainable': False, 'split': None}
save_new(OUT / 'attachment-08-audit.json', audit)
save_new(PENDING / 'source_20261123_user13900kf_08_pending.json', row8)
with REQUEST.open('w', encoding='utf-8') as f:
    json.dump(request, f, ensure_ascii=False, indent=2)
    f.write('\n')
assert read(REQUEST)['rows'][:7] == original_rows
assert all(sha(Path(p)) == expected for p, expected in protected.items())
assert all(sha(Path(h['path'])) == h['sha256'] for h, _ in baseline)
assert sha(SOURCE) == input_sha == sha(original_dest)
verification = {
    'baselineImagesCompared': 1502, 'baselineImagesUnchanged': True,
    'batchOriginalsCompared': 7, 'previousSevenRequestRowsUnchanged': True,
    'preExistingReportFilesUnchangedExceptAuthorizedRequestAppend': True,
    'requestRowsAfter': len(request['rows']), 'originalCopiedByteForByte': True,
    'cropPixelsEqualOriginalRegion': True, 'originalAndCropShareEntityGroup': True,
    'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'commitOrPushPerformed': False, 'sellerNameRecorded': False, 'facebookPageOpened': False,
}
save_new(OUT / 'attachment-08-verification.json', verification)
print(json.dumps({'original': original_fp[0], 'crop': derived,
                  'originalExistingMatches': image_audit['original']['existingMatches'],
                  'originalBatchMatches': image_audit['original']['batchMatches'],
                  'cropExistingMatches': image_audit['crop']['existingMatches'],
                  'cropBatchMatches': image_audit['crop']['batchMatches'],
                  'fpoKnownMatches': identity_matches, 'batchFpoMatches': batch_fpo_matches,
                  'verification': verification}, ensure_ascii=True, indent=2))
