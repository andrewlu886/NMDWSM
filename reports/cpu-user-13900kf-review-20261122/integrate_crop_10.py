"""Update only rows 9/10 and derived counters; never admit or train images."""
from pathlib import Path
from datetime import datetime, timezone
import copy
import json
import numpy as np
from PIL import Image, ImageOps
from review_fingerprints import read, sha, fingerprint, compare, load_baseline

OUT = Path(__file__).resolve().parent
REPO = OUT.parents[1]
DATA = Path('C:/Users/leo20/Desktop/cpu\u8a13\u7df4')
PENDING = DATA / '_\u5f85\u5be9_FB' / 'i9-13900KF'
REQUEST = OUT / 'review-request.json'
GROUP = 'user13900kf-08:L324E903'

def save_new(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')

before_bytes = REQUEST.read_bytes()
before = read(REQUEST)
assert len(before['rows']) == 10
assert not before['rows'][9].get('derivedImages')
protected = {str(p): sha(p) for p in OUT.iterdir() if p.is_file() and p != REQUEST}
image_protected = {str(p): sha(p) for p in PENDING.rglob('*')
                   if p.is_file() and p.suffix.lower() in {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}}
backup = OUT / 'review-request-before-crop-10-20261123.json'
with backup.open('xb') as f:
    f.write(before_bytes)
assert backup.read_bytes() == before_bytes

request = copy.deepcopy(before)
v7 = read(OUT / 'claude-review-v7.json')
reviewed = {r['attachmentNumber']: r for r in v7['rows']}
crop_record = read(OUT / 'claude-crop-10.json')
crop_path = Path(crop_record['path'])
assert PENDING.resolve() in crop_path.resolve().parents
candidate = fingerprint(crop_path)
h = candidate[0]
assert h['sha256'] == crop_record['sha256']
assert sha(crop_record['parentPath']) == crop_record['parentSha256'] == before['rows'][9]['sha256']
with Image.open(crop_record['parentPath']) as raw:
    original_region = ImageOps.exif_transpose(raw).convert('RGB').crop(crop_record['cropBoxXYXY'])
with Image.open(crop_path) as raw:
    actual_crop = ImageOps.exif_transpose(raw).convert('RGB')
    assert np.array_equal(np.asarray(actual_crop), np.asarray(original_region))

baseline_refs, baseline_details = load_baseline(OUT, REPO, DATA)
batch_refs = []
for r in before['rows']:
    fp = fingerprint(r['originalPath'])
    assert fp[0]['sha256'] == r['sha256']
    batch_refs.append(fp)
    for d in r.get('derivedImages', []):
        fp = fingerprint(d['path'])
        assert fp[0]['sha256'] == d['sha256']
        batch_refs.append(fp)
assert len(batch_refs) == 11
baseline_pairs = compare(candidate, baseline_refs)
batch_pairs = compare(candidate, batch_refs)
baseline_matches = [r for r in baseline_pairs if r['matchesThreshold']]
batch_matches = [r for r in batch_pairs if r['matchesThreshold']]

review_fields = ['claudeReviewStatus', 'claudeVerdict', 'formallyIncludable', 'reviewVersion',
                 'sSpecOfficialMatch', 'codexFpoAgrees', 'visuallyUsable', 'claudeReading',
                 'claudeReason', 'originalDownloadConfirmedByUser', 'mappingExplicitlyConfirmedByUser']
for number in (9, 10):
    row = request['rows'][number - 1]
    latest = reviewed[number]
    assert latest['sha256'] == row['sha256'] and latest['formallyIncludable'] is True
    for field in review_fields:
        if field in latest:
            row[field] = copy.deepcopy(latest[field])
    # v7 contains a stale false alias alongside originalDownloadConfirmedByUser=true.
    # The current human message directly confirms both downloads; normalize both aliases.
    row.update({'sourceDownloadedOriginalConfirmedByUser': True,
                'originalDownloadConfirmedByUser': True, 'mappingExplicitlyConfirmedByUser': True,
                'sourceStatus': 'user directly confirmed original download from corresponding PTT page; page not machine-verified',
                'originalBytesUnmodifiedMeaning': 'User attachment bytes preserved; user confirms downloaded source originals. Website-byte equality was not independently retrieved.',
                'readingStatus': 'reviewed by Claude v7; source original directly confirmed by user',
                'sourceConfirmation': {'confirmedIn': 'current user message',
                    'text': '\u7b2c 9\u300110 \u5f35\u6211\u5df2\u78ba\u8a8d\u662f\u81ea\u5df1\u5f9e PTT \u4e0b\u8f09\u7684\u539f\u5716'},
                'sourceReviewRecord': str(OUT / 'claude-review-v7.json'),
                'trainable': False, 'split': None})

derived = copy.deepcopy(crop_record)
derived.update({k: v for k, v in h.items()})
derived.update({
    'claudeProvidedFingerprints': {k: crop_record[k] for k in ('sha256', 'pixelHash', 'dhashHex')},
    'claudeCropRecord': str(OUT / 'claude-crop-10.json'),
    'fingerprintMethod': 'Codex prior-batch method: EXIF-normalized RGB; SHA256(RGB bytes + str(size)); resize RGB to 9x8 then grayscale, left-to-right differences, little-endian bits; 24x24 RGB MAE.',
    'fingerprintsRecomputedBy': 'codex', 'codexPixelEqualityVerified': True,
    'existingImageMatches': baseline_matches, 'withinBatchImageMatches': batch_matches,
    'entityGroup': GROUP, 'countsAsIndependentCpu': False, 'countsAsNewIndependentCpu': False,
    'mustShareSplitWith': ['user13900kf-08', 'user13900kf-08-cpu-crop', 'user13900kf-10'],
    'classificationStatus': 'boxed-window crop derivative; not an independent bare-CPU photograph',
    'claudeReviewStatus': 'reviewed', 'claudeVerdict': 'pass-derivative',
    'formallyIncludable': False, 'trainable': False, 'split': None,
})
request['rows'][9]['derivedImages'] = [derived]
request['rows'][9]['entityGroup'] = GROUP
request['rows'][9]['countsAsNewIndependentCpu'] = False
request['rows'][9]['mustShareSplitWith'] = ['user13900kf-08', 'user13900kf-08-cpu-crop', derived['id']]
assert request['rows'][:8] == before['rows'][:8]
assert before['rows'][7]['entityGroup'] == GROUP
assert before['rows'][7]['derivedImages'][0]['entityGroup'] == GROUP
request['derivedImageCount'] = sum(len(r.get('derivedImages', [])) for r in request['rows'])
request['stagedFilesIncludingDerived'] = request['uniqueStagedImages'] + request['derivedImageCount']
request['updatedUtc'] = datetime.now(timezone.utc).isoformat()
request['crop10Audit'] = str(OUT / 'crop-10-codex-audit.json')

eligible = [r['attachmentNumber'] for r in v7['rows'] if r.get('formallyIncludable')]
assert eligible == [1, 3, 4, 8, 9, 10]
summary = {'eligibleOriginals': eligible, 'completeBareOriginals': [1, 3, 4, 9],
           'boxedWindowOriginals': [8, 10], 'sameGroup': [8, '8-crop', 10, '10-crop'],
           'entityGroup': GROUP, 'derivativesOnly': ['8-crop', '10-crop'],
           'uncertain': [5, 7], 'rejected': [2, 6], 'conservativeFpoGroupsForEligibleOriginals': 5,
           'confirmedNewIndependentCpus': 0,
           'independenceLimit': 'Historical FPO/serial readings incomplete; distinct groups are estimates, not proven distinct physical CPUs.',
           'formalDatasetAdmissions': 0, 'trainingStarted': False}
audit = {'candidate': h, 'claudeProvidedFingerprints': derived['claudeProvidedFingerprints'],
         'pixelHashDifferenceExplained': 'Claude hashes RGB bytes only; Codex hashes RGB bytes followed by str((width,height)). File SHA agrees and exact parent-region equality was independently verified.',
         'baseline': baseline_details, 'baselineComparisonCount': len(baseline_pairs),
         'batchComparisonCount': len(batch_pairs), 'batchOriginalCount': 10, 'priorDerivativeCount': 1,
         'threshold': {'dhashMax': 8, 'mae24LessThan': 18},
         'existingMatches': baseline_matches, 'batchMatches': batch_matches,
         'baselinePairs': baseline_pairs, 'batchPairs': batch_pairs,
         'knownSameEntityDespiteThreshold': GROUP, 'summary': summary,
         'statusNormalization': 'Rows9/10 source confirmation aliases normalized true from direct human confirmation; v7 sourceDownloadedOriginalConfirmedByUser=false was stale.',
         'backup': str(backup), 'backupSha256': sha(backup)}
save_new(OUT / 'crop-10-codex-audit.json', audit)
save_new(OUT / 'current-eligibility-after-crop-10.json', summary)
save_new(PENDING / 'source_20261123_user13900kf_09_10_with_crop10_reviewed.json', request['rows'][8:10])
with REQUEST.open('w', encoding='utf-8') as f:
    json.dump(request, f, ensure_ascii=False, indent=2)
    f.write('\n')
after = read(REQUEST)
assert after['rows'][:8] == before['rows'][:8]
assert all(not r['trainable'] and r['split'] is None for r in after['rows'])
assert all(not d['trainable'] and d['split'] is None for r in after['rows'] for d in r.get('derivedImages', []))
assert all(sha(path) == expected for path, expected in protected.items())
assert all(sha(path) == expected for path, expected in image_protected.items())
assert all(sha(h['path']) == h['sha256'] for h, _ in baseline_refs)
save_new(OUT / 'crop-10-codex-verification.json', {
    'backupCreatedBeforeMutation': True, 'backupSha256': sha(backup),
    'unchangedRows': list(range(1, 9)), 'updatedRows': [9, 10],
    'existing1502ImagesUnchanged': True, 'allPendingImagesUnchanged': True,
    'preExistingReportsUnchangedExceptAuthorizedRequest': True,
    'derivedCount': after['derivedImageCount'], 'cropPixelsEqualOriginalRegion': True,
    'sameGroupAndNullSplitVerified': True, 'sellerNamesRecorded': False,
    'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'commitOrPushPerformed': False})
print(json.dumps({'candidate': h, 'existingMatches': baseline_matches, 'batchMatches': batch_matches,
                  'baselineCount': len(baseline_pairs), 'batchCount': len(batch_pairs),
                  'eligible': summary, 'backup': str(backup),
                  'unchangedRows': list(range(1, 9)), 'derivedCount': after['derivedImageCount']},
                 ensure_ascii=True, indent=2))
