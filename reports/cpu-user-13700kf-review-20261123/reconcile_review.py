"""Integrate independent image review without granting admission or guessing source confirmation."""
import copy
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import read, sha

REQUEST = OUT / 'review-request.json'
SOURCE = Path('C:/Users/leo20/Desktop/cpu訓練/_待審_FB/i7-13700KF/source_20261123_user13700kf_pending.json')


def write(path, value, mode='w'):
    with Path(path).open(mode, encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


assert not (OUT / 'completion-verification.json').exists(), 'Already reconciled; inspect instead of overwriting.'
request = read(REQUEST)
assert request['rows'] == read(SOURCE)
review = read(OUT / 'claude-review.json')
assert review['summary'] == {'pass': [2, 3, 4, 6], 'uncertain': [5], 'reject': [1, 7], 'distinctFpoGroupsPassing': 4}
protected = read(OUT / 'protected-before.json')
assert all(sha(path) == expected for path, expected in protected.items())
claude_files = [OUT / 'claude-review.json', OUT / 'claude-review.md']
claude_hashes = {str(p): sha(p) for p in claude_files}
original_rows = copy.deepcopy(request['rows'])
backups = []
for p in [REQUEST, SOURCE]:
    backup = OUT / (p.stem + '.before-claude-review.json')
    assert not backup.exists()
    shutil.copyfile(p, backup)
    assert sha(p) == sha(backup)
    backups.append({'path': str(p), 'backup': str(backup), 'sha256': sha(backup)})

for row, cr in zip(request['rows'], review['rows']):
    assert row['attachmentNumber'] == cr['attachmentNumber']
    assert row['codexPreliminaryReading'] == {'sku': cr['reading']['model'], 'sSpec': cr['reading']['sspec'], 'fpo': cr['reading']['fpo']}
    row.update({'claudeReviewStatus': 'reviewed', 'claudeVerdict': cr['verdict'],
                'claudeReading': cr['reading'], 'reviewedReading': copy.deepcopy(row['codexPreliminaryReading']),
                'claudeReason': cr['reason'], 'claudeRealPhoto': cr['realPhoto'],
                'claudeWatermarkAssessment': cr.get('watermark'), 'codexFinalVerdict': cr['verdict'],
                'imageQualityPass': cr['verdict'] == 'pass',
                'formallyIncludable': False, 'trainable': False, 'split': None,
                'independentUnitVerified': False,
                'countsAsNewIndependentCpu': False if cr['verdict'] == 'reject' else None})
    if row['attachmentNumber'] == 1:
        row['previousProposedEntityGroup'] = row['entityGroup']
        row['entityGroup'] = None
        row['physicalEntityStatus'] = 'not accepted as a real independent-unit photograph'
        row['privacyStatus'] = 'website branding; not an account; rejected for stock-template evidence'
        row['crossImageVisualAssessment'] = {
            'old13700K005': 'shared photo template with different SKU/S-spec text; rejected; old quarantine unchanged',
            'old12600K021': 'visibly different CPU; visual threshold false positive retained numerically',
        }
    else:
        assert row['entityGroup'] == cr['entityGroup']
    if row['attachmentNumber'] == 5:
        row['privacyStatus'] = 'pending-user-decision: shop-brand versus account-name overlay unresolved; source-only'
    if row['attachmentNumber'] == 7:
        row['mustShareSplitWith'] = 'user13700kf-06'
        row['countsAsIndependentCpu'] = False
        row['duplicateOfAttachment'] = 6

request.update({'claudeReviewStatus': 'reviewed; sources and watermark5 decision pending; no admission',
                'claudeReplyMessageId': 93, 'reconciledUtc': datetime.now(timezone.utc).isoformat(),
                'reviewOutcome': {'qualityPass': [2, 3, 4, 6], 'uncertain': [5], 'reject': [1, 7],
                                  'readablePassingFpoGroups': 4, 'verifiedNewIndependentCpus': None,
                                  'formalAdmissions': 0, 'trainingStarted': False},
                'pendingUserDecisions': [
                    {'item': 'source mapping and self-downloaded unedited originals',
                     'status': 'awaiting answer to existing async question; URLs already supplied'},
                    {'item': 'attachment5 shop-style overlay',
                     'status': 'accept only with explicit user decision; any crop requires separate instruction'},
                ]})
immutable = ['id', 'attachmentNumber', 'originalPath', 'reviewPath', 'stagedPath', 'sha256', 'pixelHash', 'dhash',
             'width', 'height', 'postUrl', 'sourceUrls', 'sourceLineNumber']
for old, row in zip(original_rows, request['rows']):
    assert all(old[k] == row[k] for k in immutable)
    assert sha(row['originalPath']) == row['sha256']
    if row['stagedPath']:
        assert sha(row['stagedPath']) == row['sha256']
    assert row['trainable'] is False and row['split'] is None and row['independentUnitVerified'] is False
write(REQUEST, request)
write(SOURCE, request['rows'])
assert read(REQUEST)['rows'] == read(SOURCE)
assert all(sha(path) == expected for path, expected in protected.items())
assert all(sha(path) == expected for path, expected in claude_hashes.items())
write(OUT / 'current-eligibility.json', {
    'qualityPassOriginals': [2, 3, 4, 6], 'uncertain': [5], 'reject': [1, 7],
    'sourceConfirmationPending': [2, 3, 4, 6], 'eligibleForAdmission': [],
    'oldIndependentEntityReadingsIncomplete': True, 'allIndependentUnitVerifiedFalse': True,
    'sourceMappingStatus': 'inferred; awaiting direct user confirmation',
    'formalAdmissions': 0, 'trainingStarted': False,
}, 'x')
write(OUT / 'codex-reconciliation.json', {
    'reviewer': 'codex', 'utc': datetime.now(timezone.utc).isoformat(), 'claudeReplyMessageId': 93,
    'agreedImageVerdicts': request['reviewOutcome'], 'readingDisagreements': [],
    'assessment1': 'Reject shared website template; do not attribute digital editing to the user.',
    'rawVisualThresholdFlagsRetained': True, 'oldLabelOrSplitChanges': False,
    'registeredBaselineImages': 1517, 'rootImagesCompared': 1523,
    'unregisteredSixR5ImagesLeftUntouched': True, 'pendingUserDecisions': request['pendingUserDecisions'],
}, 'x')
write(OUT / 'completion-verification.json', {
    'backups': backups, 'claudeFilesUnchanged': claude_hashes,
    'allProtectedFilesUnchanged': len(protected), 'registered1517ImagesUnchanged': True,
    'allRoot1523ImagesUnchanged': True, 'userOriginalImagesAndSourceTextUnchanged': True,
    'pendingUniqueImages': 4, 'attachment7SharesPendingImageWith6': True,
    'watermark1And5OriginalsNotRecopied': True, 'requestAndSourceJsonInSync': True,
    'readingDisagreements': 0, 'sourceConfirmationStillPending': True,
    'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'imagesCroppedOrEdited': False, 'filesDeletedOrMoved': False, 'commitOrPushPerformed': False,
}, 'x')
print(json.dumps({'qualityPass': [2, 3, 4, 6], 'uncertain': [5], 'reject': [1, 7],
                  'sourceConfirmationPending': True, 'formalAdmissions': 0, 'protectedUnchanged': len(protected)}, ensure_ascii=True))
