import copy
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
REQUEST = OUT / 'review-request.json'
BASELINE = ROOT / 'reports/cpu-user-13900kf-review-20261122/baseline-fingerprints.json'
STAMP = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


request = read(REQUEST)
claude_path = OUT / 'claude-review.json'
old_claude_path = OUT / 'old-identity-readings.json'
claude_hashes = {str(p): sha(p) for p in [claude_path, old_claude_path, OUT / 'claude-review.md']}
claude = read(claude_path)
assert len(request['rows']) == len(claude['rows']) == 6
pending_root = Path(request['rows'][0]['stagedPath']).parents[1]
source_json = pending_root / 'source_20261123_user5500gt_pending.json'
source_before = read(source_json)
assert source_before == request['rows']
original_rows = copy.deepcopy(request['rows'])
backups = []
for p in [REQUEST, source_json]:
    backup = OUT / (p.stem + '.before-claude-integration-' + STAMP + '.json')
    assert not backup.exists()
    shutil.copyfile(p, backup)
    assert sha(p) == sha(backup)
    backups.append({'original': str(p), 'backup': str(backup), 'sha256': sha(backup)})

resolved_serial = '9ACF317M40258'
immutable = ['attachmentNumber', 'fileName', 'originalPath', 'reviewPath', 'stagedPath', 'sha256',
             'pixelHash', 'dhash', 'width', 'height', 'sourceLineNumber', 'sourceUrls', 'postUrl']
possible_old_fpo = [r['relative'] for r in request['historicalSameModelImagesForIdentityReview']
                    if r['relative'].endswith(('_004.jpg', '_007.jpg'))]
for row, cr in zip(request['rows'], claude['rows']):
    assert all(row[k] == cr[k] for k in immutable)
    number = row['attachmentNumber']
    row.update({
        'claudeReviewStatus': 'reviewed',
        'claudeVerdict': cr['claudeVerdict'],
        'claudeReading': copy.deepcopy(cr['claudeReading']),
        'claudeReason': cr['claudeReason'],
        'claudeClarity': cr['clarity'],
        'claudeImageKind': cr['imageKind'],
        'labelConfirmed': True,
        'labelBasis': 'Visible full SKU and/or full OPN, checked against official AMD evidence; both reviewers agree on SKU.',
        'reviewedFpo': cr['claudeReading']['fpo'],
        'reviewedSerial': resolved_serial if number == 3 else cr['claudeReading']['serial'],
        'codexFinalVerdict': cr['claudeVerdict'],
        'codexSerialRecheck': 'agrees-with-Claude-after-original-pixel-viewport-review' if number == 3 else 'no-unresolved-reading-conflict',
        'readingStatus': 'reviewed; image6 FPO/serial remain null; image3 serial corrected in reviewedSerial, preliminary retained',
        'possibleHistoricalSameFpoReferences': possible_old_fpo if number == 1 else [],
        'historicalIdentityCheckComplete': False,
        'historicalIdentityCheckLimit': 'Only old bare001 has a complete independently agreed serial. Other old images contain missing or partial identity readings. Absence of a match is not proof of a new CPU.',
        'countsAsNewIndependentCpu': False if number in [4, 5] else None,
        'independentUnitVerified': False,
        'formallyIncludable': False,
        'futureSplitBlockedUntilIdentityResolved': True,
        'trainable': False,
        'split': None,
    })
    if number in [2, 3]:
        row['kind'] = '盒裝開窗'
    if number == 5:
        row['privacyStatus'] = 'not-cleared; source-only; rejected-as-duplicate'
    if number == 6:
        row['unverifiedIdentifierPartialStringsNotUsed'] = True

assert request['rows'][2]['reviewedSerial'] == resolved_serial
assert len({request['rows'][i]['entityGroup'] for i in [2, 3, 4]}) == 1
assert all(r['stagedPath'] is None for r in request['rows'] if r['attachmentNumber'] in [4, 5])
request.update({
    'claudeReviewStatus': 'reviewed; user decisions and historical identity uncertainty remain',
    'claudeReplyMessageId': 73,
    'codexReconciledUtc': datetime.now(timezone.utc).isoformat(),
    'reviewOutcome': {'imagePass': [1, 2, 3], 'uncertain': [4, 6], 'rejectDuplicate': [5],
                      'bareImagePass': [1], 'boxWindowImagePass': [2, 3],
                      'verifiedNewIndependentCpuCount': None,
                      'formalAdmissions': 0, 'trainingStarted': False},
    'pendingUserDecisions': [
        {'item': 'attachment4-watermark', 'recommendation': 'Keep pending or replace with a clean original unless the mark can be confirmed acceptable under the no-account-name rule. Do not crop/remove it.'},
        {'item': 'AMD-entity-dedup-policy', 'recommendation': 'Use legible complete SKU+serial as primary identity when both reviewers agree; use batch code for warnings/conservative grouping when serial is unreadable. No policy or split change before user decision.'},
    ],
})
old_checks = []
for item in request['historicalSameModelImagesForIdentityReview']:
    relative = item['relative']
    is_bare = '/散片/' in relative
    old_checks.append({'path': item['path'], 'sha256': item['sha256'],
                       'codexFpo': '2348SUS' if is_bare else None,
                       'codexSerial': '9ACA348M40070' if is_bare else None,
                       'status': 'readable' if is_bare else 'not-reliably-readable-at-original-resolution',
                       'usedForDefiniteIdentityMatch': is_bare})
codex_review = {
    'reviewer': 'codex', 'utc': datetime.now(timezone.utc).isoformat(),
    'claudeReplyMessageId': 73,
    'originalChecks': 'New six images and old eleven originals visually inspected; uncertain characters were not filled from filenames or partial OCR.',
    'disagreements': [{'attachmentNumber': 3, 'field': 'serial',
                      'codexPreliminary': '9ACF517M40258', 'claude': resolved_serial,
                      'codexAfterOriginalPixelRecheck': resolved_serial, 'status': 'resolved-agree-Claude',
                      'inspectionViewport': [980, 1550, 1260, 1665],
                      'inspectionOnlyFile': str(ROOT / '.cache/cpu-user-r5-5500gt-inspection-only/attachment-03-serial-viewport.png'),
                      'inspectionViewportExcludedFromDatasetAndDerivedImages': True}],
    'unresolvedSkuOrOpnDisagreements': [],
    'oldImageIndependentChecks': old_checks,
    'claudeOldPartialReadingsAcceptedAsDefiniteIdentity': False,
    'potentialHistoricalBatchLinks': {'attachment1': possible_old_fpo,
                                      'basis': 'Claude partial 2347SUS?; unresolved, not a verified duplicate or verified distinct CPU'},
    'qualityPassDoesNotProveNewPhysicalCpu': True,
    'imagePass': [1, 2, 3], 'uncertain': [4, 6], 'rejectDuplicate': [5],
    'conservativeEntityGroupingUnchanged': {'sameGroup': [3, 4, 5], 'entityGroup': 'user5500gt:2349SUS'},
    'shortfall': {'targetAdditionalDifferentBareCpus': 4,
                 'qualityPassedBareImages': 1,
                 'qualityPassedBareImagesIfWatermark4Accepted': 2,
                 'provisionalAdditionalBareImagesNeeded': [2, 3],
                 'finalDifferentEntityShortfall': None,
                 'limit': '2-3 is provisional image-quality count only; full historical identity exclusion and user policy decision may increase shortfall.'},
    'pendingUserDecisions': request['pendingUserDecisions'],
    'formalAdmissions': 0, 'trainingStarted': False,
}
write(REQUEST, request)
write(source_json, request['rows'])
write(OUT / 'codex-review.json', codex_review)

baseline = read(BASELINE)
assert len(baseline) == 1502
assert all(sha(r['path']) == r['sha256'] for r in baseline)
for before, after in zip(original_rows, request['rows']):
    assert all(before[k] == after[k] for k in immutable)
    assert sha(after['originalPath']) == after['sha256']
    if after['stagedPath']:
        assert sha(after['stagedPath']) == after['sha256']
    assert not after['trainable'] and after['split'] is None and not after['formallyIncludable']
assert all(sha(path) == expected for path, expected in claude_hashes.items())
assert sha(request['rows'][0]['sourceFile']) == request['rows'][0]['sourceFileSha256']
assert read(source_json) == read(REQUEST)['rows']
verification = {
    'backups': backups,
    'sourceOriginalImagesUnchanged': 6, 'sourceTextUnchanged': True,
    'oldDatasetImagesUnchanged': 1502,
    'stagedImagesUnchanged': 4, 'sourceOnlyWatermarkImages': [4, 5],
    'claudeFilesPreserved': claude_hashes,
    'sourceMappingAndRawDownloadConfirmedByUser': True,
    'reviewedManifestRows': 6, 'metadataAndPendingSourceJsonInSync': True,
    'imagePassed': [1, 2, 3], 'uncertain': [4, 6], 'rejectDuplicate': [5],
    'unresolvedIdentifierDisagreements': 0,
    'oldPartialReadingsNotPromotedToDefiniteIdentity': True,
    'historicalIdentityUniquenessNotClaimed': True,
    'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'datasetImagesCroppedOrRetouched': False, 'inspectionViewportExcludedFromTraining': True,
    'commitOrPushPerformed': False, 'sellerOrAccountNamesRecorded': False,
}
write(OUT / 'completion-verification.json', verification)
print(json.dumps({'imagePass': [1, 2, 3], 'uncertain': [4, 6], 'reject': [5],
                  'oldImagesUnchanged': len(baseline), 'sourceJsonInSync': True,
                  'serial3Recheck': resolved_serial, 'backups': backups}, ensure_ascii=True))
