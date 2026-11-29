"""Verify Claude's crop and record reviewed metadata, preserving earlier index versions."""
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
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
PENDING = DATA / '_待審_FB/Ultra 9 285/source_20261124_useru9285_pending.json'
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha
from PIL import Image, ImageOps


def save_new(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


request = read(OUT / 'review-request.json')
assert read(PENDING) == request['rows']
claude = read(OUT / 'claude-review.json')
crop = read(OUT / 'claude-crop-03.json')
raw_records = {str(OUT / n): sha(OUT / n) for n in ['claude-review.json', 'claude-crop-03.json']}
q = {r['attachmentNumber']: r for r in request['rows']}
c = {r['number']: r for r in claude['rows']}
assert set(q) == set(c) == {1, 2, 3}
for n in q:
    assert c[n]['verdict'] == 'pass'
    assert q[n]['codexPreliminaryReading'] == {'sku': c[n]['reading']['model'],
           'sSpec': c[n]['reading']['sspec'], 'fpo': c[n]['reading']['fpo']}
    assert sha(q[n]['originalPath']) == sha(q[n]['reviewPath']) == q[n]['sha256'] == c[n]['sha256']
crop_path = Path(crop['path'])
assert crop['sha256'] == sha(crop_path) == 'd845de80e73707de50bf2a8ca00081453a1fd43258212d30e37444b0bd353983'
assert crop['parentSha256'] == q[3]['sha256'] == sha(crop['parentPath'])
assert crop['cropBoxXYXY'] == [610, 322, 835, 568]
with Image.open(crop['parentPath']) as original, Image.open(crop_path) as derived:
    region = ImageOps.exif_transpose(original).convert('RGB').crop(tuple(crop['cropBoxXYXY']))
    pixels = ImageOps.exif_transpose(derived).convert('RGB')
    assert region.size == pixels.size == (225, 246) and region.tobytes() == pixels.tobytes()
    assert hashlib.sha256(pixels.tobytes()).hexdigest() == crop['pixelHashRgbOnly']
assert crop['verdict'] == 'pass-derivative' and crop['reading'] == c[3]['reading']
assert crop['derivedFrom'] == crop['mustShareSplitWith'] == q[3]['id']
assert crop['entityGroup'] == q[3]['entityGroup'] and crop['countsAsIndependentCpu'] is False
candidate = fingerprint(crop_path)
ext = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
def images(folder):
    return sorted(p.resolve() for p in folder.rglob('*') if p.is_file() and p.suffix.lower() in ext)
base = Path(request['baselineSplit']['path'])
assert sha(base) == request['baselineSplit']['sha256']
plan = read(base)['rows']; registered = {str(Path(r['path']).resolve()): r for r in plan}
paths = [p for p in images(DATA) if not p.relative_to(DATA).parts[0].startswith('_')]
assert len(paths) == len(registered) == 1527 and set(registered) == {str(p) for p in paths}
refs = []
for i, p in enumerate(paths, 1):
    h, thumb = fingerprint(p)
    assert h['sha256'] == registered[str(p)]['sha256']
    refs.append((h, thumb))
    if i % 300 == 0:
        print(json.dumps({'cropAuditFormalImagesDecoded': i, 'total': len(paths)}), flush=True)
pending_paths = [p for p in images(DATA / '_待審_FB') if p != crop_path.resolve()]
archive_paths = images(ARCHIVE)
formal_pairs = compare(candidate, refs)
pending_pairs = compare(candidate, [fingerprint(p) for p in pending_paths])
archive_pairs = compare(candidate, [fingerprint(p) for p in archive_paths])
parent_paths = {str(Path(q[3]['originalPath']).resolve()), str(Path(q[3]['reviewPath']).resolve())}
matches = [{'scope': scope, 'expectedParentRelationship': p['path'] in parent_paths, **p}
           for scope, pairs in [('formal', formal_pairs), ('pending', pending_pairs), ('archive', archive_pairs)]
           for p in pairs if p['matchesThreshold']]
unexpected = [r for r in matches if not r['expectedParentRelationship']]
save_new(OUT / 'crop-03-codex-audit.json', {
    'utc': datetime.now(timezone.utc).isoformat(), 'fingerprint': candidate[0],
    'cropPixelsExactlyEqualOriginalRegion': True, 'cropBoxXYXY': crop['cropBoxXYXY'],
    'parentSha256': crop['parentSha256'], 'formalCount': len(refs),
    'pendingCountExcludingOwnCrop': len(pending_paths), 'archiveCount': len(archive_paths),
    'allReferencesFreshlyDecoded': True, 'cacheUsed': False,
    'threshold': {'sameShaOrNormalizedPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
    'formalPairs': formal_pairs, 'pendingPairs': pending_pairs, 'archivePairs': archive_pairs,
    'matches': matches, 'unexpectedMatches': unexpected,
})
protected = read(OUT / 'protected-before.json')
assert all(Path(p).is_file() and sha(p) == h for p, h in protected.items())
backup = OUT / 'backups-before-claude-integration'; backup.mkdir(exist_ok=False)
for p in [OUT / 'review-request.json', PENDING]:
    dest = backup / p.name
    with p.open('rb') as a, dest.open('xb') as b:
        shutil.copyfileobj(a, b)
    assert sha(dest) == sha(p)
for n in q:
    row, reviewed = q[n], c[n]
    row.update({'claudeReviewStatus': 'reviewed', 'claudeVerdict': 'pass', 'claudeReading': reviewed['reading'],
                'reviewedReading': {'sku': reviewed['reading']['model'], 'sSpec': reviewed['reading']['sspec'],
                                    'fpo': reviewed['reading']['fpo']}, 'claudeReason': reviewed['reason'],
                'codexFinalVerdict': 'pass', 'imageQualityPass': True,
                'readingStatus': 'Codex and Claude independently read originals; agreement',
                'trainable': False, 'split': None, 'formallyIncludable': False, 'independentUnitVerified': False})
derivative = copy.deepcopy(crop)
derivative.update({k: v for k, v in candidate[0].items() if k != 'path'})
derivative.update({'claudeVerdict': 'pass-derivative', 'claudeReviewStatus': 'reviewed',
                   'sourceConfirmation': 'confirmed-by-user', 'sourceDownloadedOriginalConfirmedByUser': True,
                   'mappingExplicitlyConfirmedByUser': True, 'imageToPageMatchVerified': False,
                   'sourceUrl': q[3]['sourceUrl'], 'sourceLineNumber': 3,
                   'rawClaudeSourceConfirmationWasStale': crop.get('sourceConfirmation') == 'pending',
                   'cropPixelsExactlyEqualOriginalRegionVerifiedByCodex': True,
                   'countsAsNewIndependentCpu': False, 'formallyIncludable': False, 'trainable': False,
                   'split': None, 'independentUnitVerified': False,
                   'dedupUnexpectedMatchCount': len(unexpected)})
q[3]['derivedImages'] = [derivative]
request.update({'claudeReviewStatus': 'reviewed', 'claudeReplyMessageId': 110,
                'formalAdmissionAuthorized': False, 'trainingStarted': False,
                'reviewOutcome': {'qualityPassOriginals': [1, 2, 3], 'passDerivatives': [crop['id']],
                                  'readingDisagreements': [], 'formalAdmissions': 0, 'distinctNewFpoGroups': 3},
                'reconciledUtc': datetime.now(timezone.utc).isoformat()})
for p, value in [(OUT / 'review-request.json', request), (PENDING, request['rows'])]:
    with p.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2); f.write('\n')
same_label = [r for r in plan if r['label'] == 'Ultra 9 285' and Path(r['path']).parent.name == '散片']
active_groups = {r.get('entityGroup') or r.get('jointGroup') for r in same_label if r.get('split') is not None}
assert len(active_groups) == 1
save_new(OUT / 'codex-reconciliation.json', {
    'claudeReplyMessageId': 110, 'qualityPassOriginals': [1, 2, 3], 'passDerivatives': [crop['id']],
    'readingDisagreements': [], 'allSourcesConfirmedByUser': True, 'imageToPageMatchVerified': False,
    'cropPixelsExactlyEqualOriginalRegion': True, 'cropUnexpectedDedupMatches': unexpected,
    'distinctNewFpoGroups': 3, 'currentFormalUsableBareGroups': 1,
    'prospectiveUsableBareGroupsIfAll3OriginalGroupsAdmitted': 4,
    'historicalKnownBareGroupsIncludingExcluded': 2,
    'countClarification': 'L503F562 has split=null and is not usable. L451G685 has one test image. No current increase before admission; crop is same group as original3.',
    'formalAdmissionAuthorized': False, 'formalAdmissions': 0, 'trainingStarted': False,
    'claudeRawRecordsUnmodified': raw_records,
})
save_new(OUT / 'current-eligibility.json', {
    'qualityPassOriginals': [1, 2, 3], 'qualityPassDerivatives': [crop['id']],
    'sourcesConfirmed': True, 'originalsDedup': 'no matches',
    'cropUnexpectedDedupMatches': unexpected, 'distinctNewFpoGroups': 3,
    'currentFormalUsableBareGroups': 1, 'formalAdmissionAuthorized': False,
    'formallyIncludableNow': [], 'formalAdmissions': 0, 'trainable': False, 'split': None,
    'allIndependentUnitVerifiedFalse': True, 'trainingStarted': False,
})
assert read(PENDING) == read(OUT / 'review-request.json')['rows']
assert all(sha(p) == h for p, h in raw_records.items())
assert all(Path(p).is_file() and sha(p) == h for p, h in protected.items())
save_new(OUT / 'completion-verification.json', {
    'formalRegisteredImagesUnchanged': 1527, 'rootImages': 1527, 'unregisteredRootImages': 0,
    'protectedFilesUnchanged': len(protected), 'claudeRawRecordsUnmodified': True,
    'priorRequestAndSourceBackedUp': True, 'requestSourceRowsEqual': True,
    'cropSha256': candidate[0]['sha256'], 'cropPixelHash': candidate[0]['pixelHash'],
    'cropDhash': candidate[0]['dhash'], 'cropPixelsEqualParentRegion': True,
    'cropUnexpectedDedupMatches': len(unexpected), 'formalAdmissions': 0,
    'trainingStarted': False, 'packagesInstalled': False, 'filesDeletedOrMoved': False,
    'commitOrPushPerformed': False, 'websitesOpened': False,
})
print(json.dumps({'review': 'complete', 'originalsPass': 3, 'derivativesPass': 1,
                  'cropFingerprint': candidate[0], 'cropMatches': matches, 'unexpectedCropMatches': len(unexpected),
                  'protectedUnchanged': len(protected), 'formalAdmissions': 0}, ensure_ascii=True), flush=True)
