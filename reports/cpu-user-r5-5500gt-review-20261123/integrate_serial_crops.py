"""Record Claude's three existing crops and the user-approved AMD serial grouping; no admission."""
import copy
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
OLD_REVIEW = ROOT / 'reports/cpu-user-13900kf-review-20261122'
sys.path.insert(0, str(OLD_REVIEW))
from review_fingerprints import compare, fingerprint, read, sha
from PIL import Image, ImageOps

DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
REQUEST = OUT / 'review-request.json'
SOURCE_JSON = DATA / '_待審_FB/R5-5500GT/source_20261123_user5500gt_pending.json'
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
STAMP = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
FINAL_SERIALS = {1: '9ABL720X30058', 2: '9AMM271R50312', 3: '9ACF317M40258',
                 4: '9ABM246X30013', 5: '9ABM246X30013', 6: None}


def save_new(path, data):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def formal_paths():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file()
                  and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def collect_protected():
    paths = set()
    for root in [ROOT / 'models/cpu-vision', ROOT / 'scripts/cpu_vision',
                 ROOT / 'src/services/cpu-vision', OLD_REVIEW, DATA / '_待審_FB',
                 Path('C:/Users/leo20/Desktop/新增資料夾 (2)/R5 5500GT')]:
        paths.update(p.resolve() for p in root.rglob('*') if p.is_file())
    paths.update(p.resolve() for p in OUT.iterdir() if p.is_file())
    for name in ['.cache/cpu-vision/dataset.json', 'public/AiService.js', 'public/server.js', 'public/valuation.html']:
        path = ROOT / name
        if path.exists():
            paths.add(path.resolve())
    return {str(p): sha(p) for p in sorted(paths) if p not in {REQUEST.resolve(), SOURCE_JSON.resolve()}}


assert not (OUT / 'serial-crops-verification.json').exists(), 'This integration was already performed; stop.'
request = read(REQUEST)
before_request = copy.deepcopy(request)
assert read(SOURCE_JSON) == request['rows']
rows = {r['attachmentNumber']: r for r in request['rows']}
claude = {r['attachmentNumber']: r for r in read(OUT / 'claude-review.json')['rows']}
protected = collect_protected()
original_fingerprints = {n: fingerprint(r['originalPath']) for n, r in rows.items()}
assert all(h['sha256'] == rows[n]['sha256'] for n, (h, _) in original_fingerprints.items())
crop_records = {n: read(OUT / f'claude-crop-{n:02d}.json') for n in [2, 3, 4]}
crop_fingerprints = {}
pixel_checks = []
for n, record in crop_records.items():
    h, thumb = fingerprint(record['path'])
    assert h['sha256'] == record['sha256'] and h['width'] == record['width'] and h['height'] == record['height']
    assert record['parentSha256'] == rows[n]['sha256'] == sha(record['parentPath'])
    assert record['entityGroup'] == 'user5500gt:' + FINAL_SERIALS[n]
    with Image.open(record['parentPath']) as opened_parent, Image.open(record['path']) as opened_crop:
        parent = ImageOps.exif_transpose(opened_parent).convert('RGB')
        crop = ImageOps.exif_transpose(opened_crop).convert('RGB')
        region = parent.crop(tuple(record['cropBoxXYXY']))
        assert region.size == crop.size and region.tobytes() == crop.tobytes()
        rgb_hash = hashlib.sha256(crop.tobytes()).hexdigest()
        assert rgb_hash == record['pixelHashRgbOnly']
    crop_fingerprints[n] = (h, thumb)
    pixel_checks.append({'attachmentNumber': n, 'pixelEqualityVerifiedIndependently': True,
                         'sha256MatchesClaude': True, 'claudeRgbOnlyHashVerified': rgb_hash})

current = formal_paths()
assert len(current) == 1510, 'Unexpected formal inventory; stop and report latest state.'
old_reference = read(ROOT / 'models/cpu-vision/runs/20261123-13900kf-topup/latest-formal-fingerprints.json')
admitted = read(ROOT / 'models/cpu-vision/runs/20261123-13900kf-topup/manifest-topup.json')
expected = {str(Path(r['path']).resolve()): r['sha256'] for r in old_reference}
expected.update({str(Path(r['destinationPath']).resolve()): r['sha256'] for r in admitted})
assert {str(p) for p in current} == set(expected)
baseline = []
for i, path in enumerate(current):
    h, thumb = fingerprint(path)
    assert h['sha256'] == expected[str(path)], 'Formal image changed since admission; stop.'
    baseline.append((h, thumb))
    if (i + 1) % 300 == 0:
        print(json.dumps({'freshFormalImagesDecoded': i + 1, 'total': len(current)}), flush=True)

pair_audits = []
for n, candidate in crop_fingerprints.items():
    original_pairs = compare(candidate, list(original_fingerprints.values()))
    other_crops = [v for number, v in crop_fingerprints.items() if number != n]
    crop_pairs = compare(candidate, other_crops)
    formal_pairs = compare(candidate, baseline)
    pair_audits.append({'attachmentNumber': n, 'sha256': candidate[0]['sha256'],
                        'formalPairs': formal_pairs, 'originalBatchPairs': original_pairs, 'otherCropPairs': crop_pairs})
audit = {
    'utc': datetime.now(timezone.utc).isoformat(), 'formalCount': len(baseline),
    'allFormalImagesFreshlyDecoded': True, 'cacheUsed': False,
    'threshold': {'exactShaOrPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
    'comparisons': pair_audits,
    'matches': [{'cropAttachmentNumber': a['attachmentNumber'], 'scope': scope, **p}
                for a in pair_audits for scope, pairs in [('formal', a['formalPairs']),
                ('batch-original', a['originalBatchPairs']), ('other-crop', a['otherCropPairs'])]
                for p in pairs if p['matchesThreshold']],
    'formalComparisons': 3 * len(baseline), 'batchOriginalComparisons': 18,
    'directedCropComparisons': 6, 'uniqueCropPairs': 3,
    'identityVsVisualSimilarity': 'Serial identity and visual near-duplicate flags are recorded separately; neither establishes historical uniqueness.',
}
save_new(OUT / 'serial-crops-dedup-audit.json', audit)
save_new(OUT / 'serial-crops-formal-fingerprints.json', [r[0] for r in baseline])

# Backup the exact old manifests before either authorized mutation.
backups = []
for path in [REQUEST, SOURCE_JSON]:
    destination = OUT / (path.stem + '.before-serial-crops-' + STAMP + '.json')
    assert not destination.exists()
    shutil.copyfile(path, destination)
    assert sha(path) == sha(destination)
    backups.append({'path': str(path), 'backup': str(destination), 'sha256': sha(destination)})

history = []
for n, row in rows.items():
    old_group = row['entityGroup']
    serial = FINAL_SERIALS[n]
    assert claude[n]['claudeReading']['serial'] == serial
    assert row['reviewedSerial'] == serial
    new_group = 'user5500gt:' + serial if serial else old_group
    change = {'attachmentNumber': n, 'previousEntityGroup': old_group, 'entityGroup': new_group,
              'basis': 'SKU+complete-serial' if serial else 'unresolved serial and batch; no new entity count',
              'policySource': 'AI Bridge main #77; directly requested by user in current chat',
              'utc': datetime.now(timezone.utc).isoformat()}
    row['previousEntityGroup'] = old_group
    row.setdefault('entityGroupHistory', []).append(change)
    row['entityGroup'] = new_group
    row['identityGroupingBasis'] = change['basis']
    row['identityRuleScope'] = 'AMD new user5500gt batch only; no old AMD or Intel records changed'
    row['batchCodeMatchAttachments'] = [other for other, r in rows.items()
                                       if other != n and row['reviewedFpo'] is not None and r['reviewedFpo'] == row['reviewedFpo']]
    row['sameSerialAttachments'] = [other for other, s in FINAL_SERIALS.items() if other != n and serial and s == serial]
    row['legacyFpoGrouping'] = {'entityGroup': old_group,
                               'withinBatchFpoMatches': copy.deepcopy(row.get('withinBatchFpoMatches', [])),
                               'usedAsCurrentEntityKey': False}
    row['identityLimit'] = 'Complete serial distinguishes within-batch AMD entities. Unknown/incomplete serial falls back to SKU+batch conservatively; if both are unreadable it remains unresolved. Historical identifiers incomplete: no verified-new-CPU claim.'
    row['countsAsUniqueSerialGroupWithinBatch'] = n in [1, 2, 3, 4]
    row['countsAsNewIndependentCpu'] = None if n in [1, 2, 3, 4] else False
    row['independentUnitVerified'] = False
    row['trainable'], row['split'], row['formallyIncludable'] = False, None, False
    if n == 4:
        row['previousClaudeVerdict'] = row['claudeVerdict']
        row['claudeVerdict'] = row['codexFinalVerdict'] = 'pass'
        row['claudeReason'] = claude[n]['claudeReason']
        row['privacyStatus'] = 'user-accepted-corner-shop-mark; original retained in user-source-folder'
        row['privacyNote'] = 'User acceptance described in Bridge #78; no watermark text recorded; original not recopied or edited.'
        row['userAcceptedShopMark'] = True
    history.append(change)

for n, record in crop_records.items():
    row = rows[n]
    assert not row.get('derivedImages'), 'Derived metadata already exists; avoid duplicate integration.'
    fingerprints = crop_fingerprints[n][0]
    a = next(a for a in pair_audits if a['attachmentNumber'] == n)
    derived = copy.deepcopy(record)
    derived['claudeProvidedFingerprints'] = {k: record[k] for k in ['sha256', 'pixelHashRgbOnly', 'dhash', 'dhashHex'] if k in record}
    derived.update({k: v for k, v in fingerprints.items() if k != 'path'})
    derived.update({
        'kind': '盒裝開窗裁切' if n in [2, 3] else '裸片裁切',
        'derivedFrom': row['id'], 'derivedFromPath': record['parentPath'],
        'derivedFromSha256': row['sha256'],
        'entityGroup': row['entityGroup'], 'parentPreviousEntityGroup': row['previousEntityGroup'],
        'mustShareSplitWith': row['id'], 'mustShareEntityGroupWith': row['id'],
        'claudeVerdict': 'pass-derivative',
        'claudeVerdictEvidence': 'claude-crop record and AI Bridge main #' + ('78' if n == 4 else '80'),
        'claudeCropRecord': str(OUT / f'claude-crop-{n:02d}.json'), 'claudeReviewStatus': 'reviewed',
        'codexVisualVerdict': 'usable-derivative; not an independent bare original',
        'fingerprintMethod': 'EXIF transpose -> RGB; pixelHash=SHA256(RGB bytes + str((width,height))); RGB resize(9,8) -> L -> right>left little-endian dHash; RGB 24x24 MAE',
        'pixelEqualityVerifiedIndependently': True, 'resized': False, 'retouched': False,
        'label': row['targetModel'], 'reading': copy.deepcopy(row['claudeReading']),
        'postUrl': row['postUrl'], 'sourceUrls': copy.deepcopy(row['sourceUrls']),
        'postDate': row['postDate'], 'sourceDownloadedOriginalConfirmedByUser': True,
        'labelEvidence': 'Visible OPN matches parent SKU; complete serial independently reviewed. Image2 keeps the original box-window obstruction at the start of the model line.',
        'countsAsIndependentCpu': False, 'countsAsNewIndependentCpu': False,
        'independentUnitVerified': False, 'trainable': False, 'split': None, 'formallyIncludable': False,
        'formalImageMatches': [p for p in a['formalPairs'] if p['matchesThreshold']],
        'withinBatchOriginalMatches': [p for p in a['originalBatchPairs'] if p['matchesThreshold']],
        'otherDerivedMatches': [p for p in a['otherCropPairs'] if p['matchesThreshold']],
        'dedupStatus': 'matched-requires-review' if any(p['matchesThreshold'] for key in ['formalPairs', 'originalBatchPairs', 'otherCropPairs'] for p in a[key]) else 'no-threshold-match',
        'futureUseRecommendation': 'Prefer crop4 over watermark original for future training; keep box-window crops2/3 as same-entity reading supplements. No selection/weighting/training executed now.',
    })
    row['derivedImages'] = [derived]

previous_top = {k: copy.deepcopy(request.get(k)) for k in ['reviewOutcome', 'pendingUserDecisions', 'claudeReviewStatus']}
request['previousReviewOutcomeBeforeSerialCrops'] = previous_top
request['claudeReviewStatus'] = 'reviewed; serial policy and three derived images integrated; not admitted'
request['claudeFollowupMessageIds'] = [77, 78, 80]
request['updatedUtc'] = datetime.now(timezone.utc).isoformat()
request['derivedImageCount'] = 3
request['identityPolicy'] = {
    'vendor': 'AMD', 'scope': 'this new R5-5500GT batch only',
    'primary': 'SKU+legible-complete-serial', 'fallback': 'SKU+batch-code if serial unreadable or incomplete',
    'bothUnreadable': 'unresolved; not counted as a new entity',
    'historicalAMDModified': False, 'intelModified': False, 'sourceMessageId': 77,
}
request['entityGroupingHistory'] = history
request['pendingUserDecisions'] = []
request['resolvedUserDecisions'] = [
    {'item': 'attachment4-shop-mark', 'resolution': 'accepted original; cropped derivative also authorized; no original recopy or edit', 'sourceMessage': 78},
    {'item': 'AMD-entity-dedup-policy', 'resolution': 'complete serial primary, SKU+batch fallback; applied to current batch only', 'sourceMessage': 77},
]
request['reviewOutcome'] = {
    'imagePass': [1, 2, 3, 4], 'uncertain': [6], 'rejectDuplicate': [5],
    'bareImagePass': [1, 4], 'boxWindowImagePass': [2, 3],
    'derivedPass': [rows[n]['derivedImages'][0]['id'] for n in [2, 3, 4]],
    'readableSerialGroups': 4, 'unresolvedIdentityAttachments': [6],
    'verifiedNewIndependentCpuCount': None, 'formalAdmissions': 0, 'trainingStarted': False,
}
immutable = ['id', 'attachmentNumber', 'fileName', 'originalPath', 'reviewPath', 'stagedPath', 'sha256',
             'pixelHash', 'dhash', 'width', 'height', 'sourceLineNumber', 'sourceUrls', 'postUrl',
             'codexPreliminaryFpo', 'codexPreliminarySerial', 'reviewedSerial', 'reviewedFpo']
for old, row in zip(before_request['rows'], request['rows']):
    assert all(old[k] == row[k] for k in immutable)
assert rows[3]['entityGroup'] != rows[4]['entityGroup'] == rows[5]['entityGroup']
assert rows[6]['reviewedSerial'] is None and rows[6]['reviewedFpo'] is None and not rows[6]['countsAsNewIndependentCpu']
assert len({rows[n]['entityGroup'] for n in [1, 2, 3, 4]}) == 4
for row in request['rows']:
    for item in [row, *row.get('derivedImages', [])]:
        assert item['trainable'] is False and item['split'] is None and item['formallyIncludable'] is False
        assert item['independentUnitVerified'] is False
    for derived in row.get('derivedImages', []):
        assert derived['entityGroup'] == row['entityGroup'] and derived['derivedFrom'] == row['id']

def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


assert all(sha(path) == expected_sha for path, expected_sha in protected.items()), 'Protected input changed before mutation.'
assert current == formal_paths() and all(sha(h['path']) == h['sha256'] for h, _ in baseline)
write(REQUEST, request)
write(SOURCE_JSON, request['rows'])
assert read(REQUEST)['rows'] == read(SOURCE_JSON)
assert all(sha(path) == expected_sha for path, expected_sha in protected.items()), 'Protected file changed.'
assert current == formal_paths() and all(sha(h['path']) == h['sha256'] for h, _ in baseline)
save_new(OUT / 'codex-serial-crops-review.json', {
    'reviewer': 'codex', 'utc': datetime.now(timezone.utc).isoformat(),
    'bridgeContext': [77, 78, 80], 'entityGroupingHistory': history,
    'currentGroups': {str(n): row['entityGroup'] for n, row in rows.items()},
    'imageVerdicts': request['reviewOutcome'], 'cropPixelChecks': pixel_checks,
    'cropFingerprints': {str(n): h for n, (h, _) in crop_fingerprints.items()},
    'dedupMatches': audit['matches'],
    'recommendation': '未來第4張優先用無商家標記的裁切版，原圖留作來源追溯；第2、3張裁切作同顆CPU的讀字補充。原圖和裁切不能跨split，也不另計顆數；本次不選定訓練圖或權重。',
    'historicalIdentityLimit': 'Old unreadable/partial serials are not treated as proof of a new physical CPU.',
})
verification = {
    'backupsCreatedBeforeMutation': backups, 'authorizedModifiedFiles': [str(REQUEST), str(SOURCE_JSON)],
    'sourceJsonMatchesRequestRows': True, 'cropCount': 3, 'cropPixelChecks': pixel_checks,
    'freshFormalCount': len(baseline), 'formalImagesUnchanged': len(baseline),
    'formalImageNearMatches': sum(m['scope'] == 'formal' for m in audit['matches']),
    'batchOriginalNearMatches': sum(m['scope'] == 'batch-original' for m in audit['matches']),
    'directedCropNearMatches': sum(m['scope'] == 'other-crop' for m in audit['matches']),
    'userOriginalsAndAllExistingPendingImagesUnchanged': True,
    'oldIntelAdmissionAndOldAmdDataUnchanged': True, 'protectedFileCount': len(protected),
    'protectedFileSha256': protected, 'oldGroupHistoryRetained': True,
    'readableSerialGroups': 4, 'unresolvedAttachment': 6,
    'sameGroupAttachments': [4, 5, '4-crop'], 'separateSerialAttachment': 3,
    'allTrainableFalseAndSplitNull': True, 'formalAdmissions': 0, 'trainingStarted': False,
    'newImagesCreatedOrRecopied': False, 'packagesInstalled': False, 'commitOrPushPerformed': False,
}
save_new(OUT / 'serial-crops-verification.json', verification)
print(json.dumps({'integratedCrops': [2, 3, 4], 'latestFormalCount': len(baseline), 'dedupMatches': audit['matches'],
                  'groups': {n: r['entityGroup'] for n, r in rows.items()}, 'backups': backups,
                  'trainable': False, 'split': None, 'formalAdmissions': 0}, ensure_ascii=True), flush=True)
