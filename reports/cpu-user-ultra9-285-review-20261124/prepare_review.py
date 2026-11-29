"""Prepare three user-confirmed Ultra 9 285 photographs; no admission or training."""
import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
SOURCE = ARCHIVE / 'Ultra 9 285'
SOURCE_TEXT = SOURCE / '圖片查詢.txt'
PENDING = DATA / '_待審_FB/Ultra 9 285'
BASE = ROOT / 'models/cpu-vision/runs/20261123-14600-topup/split-plan.json'
INPUTS = [SOURCE / name for name in ['1.webp', '2.jpg', '3.jpg']]
FPOS = ['X513N699', 'L503F191', 'L448G648']
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha


def save_new(path, value):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def images(folder):
    return sorted(p.resolve() for p in folder.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS)


def formal_root_images():
    return [p for p in images(DATA) if not p.relative_to(DATA).parts[0].startswith('_')]


assert not (OUT / 'review-request.json').exists() and not PENDING.exists()
urls = {int(n): u for n, u in re.findall(r'(?m)^\s*(\d+)\.\s*(https?://\S+)',
                                       SOURCE_TEXT.read_text(encoding='utf-8-sig'))}
assert set(urls) == {1, 2, 3}
canonical_urls = {n: urlunsplit((urlsplit(u).scheme, urlsplit(u).netloc, urlsplit(u).path, '', ''))
                  for n, u in urls.items()}
plan = read(BASE)
registered = {str(Path(r['path']).resolve()): r for r in plan['rows']}
assert len(plan['rows']) == len(registered) == 1527
current = formal_root_images()
assert {str(p) for p in current} == set(registered), 'Current formal tree differs from latest1527 plan.'
previous_pending = images(DATA / '_待審_FB')
previous_archived = [p for p in images(ARCHIVE) if SOURCE not in p.parents]
protected_paths = set()
for directory in [DATA, ARCHIVE, ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src',
                  ROOT / 'scripts/cpu_vision', ROOT / 'data/cpu-library',
                  *[p for p in (ROOT / 'reports').glob('cpu-user-*') if p.is_dir() and p != OUT]]:
    protected_paths.update(p.resolve() for p in directory.rglob('*') if p.is_file())
protected_paths.add(ROOT / '.cache/cpu-vision/dataset.json')
protected = {str(p): sha(p) for p in sorted(protected_paths)}
save_new(OUT / 'protected-before.json', protected)
refs = []
for i, path in enumerate(current, 1):
    h, thumbnail = fingerprint(path)
    assert h['sha256'] == registered[str(path)]['sha256'], 'Existing registered file changed.'
    refs.append((h, thumbnail))
    if i % 300 == 0:
        print(json.dumps({'formalImagesFreshlyDecoded': i, 'total': len(current)}), flush=True)
pending_refs = [fingerprint(p) for p in previous_pending]
archive_refs = [fingerprint(p) for p in previous_archived]
candidates = [fingerprint(p) for p in INPUTS]
official_file = ROOT / 'reports/cpu-vision-official-codes-20261122/official-codes-by-model.json'
official = read(official_file)['Ultra 9 285']
assert any(r['code'] == 'SRQD4' for r in official)
official_url = next(r['url'] for r in official if r['code'] == 'SRQD4')
historical_file = ROOT / '.cache/cpu-topup2-20261122/existing-identity-text.json'
historical = read(historical_file) if historical_file.exists() else {}
rows, audits, ledger = [], [], []
for number, (source, candidate, fpo) in enumerate(zip(INPUTS, candidates, FPOS), 1):
    h, _ = candidate
    pairs = compare(candidate, refs)
    pending_pairs = compare(candidate, pending_refs)
    archive_pairs = compare(candidate, archive_refs)
    batch_pairs = compare(candidate, [r for i, r in enumerate(candidates, 1) if i != number])
    matched = lambda pairs: [p for p in pairs if p['matchesThreshold']]
    exact_old = any(p['shaMatch'] or p['pixelMatch'] for p in matched(pairs + pending_pairs + archive_pairs))
    staged = None
    if not exact_old:
        folder = PENDING / '散片'; folder.mkdir(parents=True, exist_ok=True)
        destination = folder / f'user_20261124_u9285_{number:02d}_{h["sha256"][:10]}{source.suffix}'
        with source.open('rb') as a, destination.open('xb') as b:
            shutil.copyfileobj(a, b)
        assert sha(destination) == h['sha256']
        staged = str(destination)
        ledger.append({'id': f'useru9285-{number:02d}', 'sourcePath': str(source), 'pendingPath': staged,
                       'sha256': h['sha256'], 'exclusiveCreate': True, 'postCopyShaVerified': True, 'reencoded': False})
    row = {
        'id': f'useru9285-{number:02d}', 'attachmentNumber': number, 'fileName': source.name,
        'targetModel': 'Ultra 9 285', 'kind': '散片' if number != 3 else '散片與散熱器同框',
        'originalPath': str(source), 'reviewPath': staged or str(source), 'stagedPath': staged,
        **{k: v for k, v in h.items() if k != 'path'},
        'originalBytesUnmodified': True, 'sourceFolderUnmodified': True,
        'codexPreliminaryReading': {'sku': 'Ultra 9 285', 'sSpec': 'SRQD4', 'fpo': fpo},
        'readingStatus': 'preliminary; independent Claude original-image review pending',
        'officialSspec': 'SRQD4', 'officialSspecUrl': official_url,
        'labelEvidence': 'Visible285 without K suffix and SRQD4, plus retained official Intel ordering evidence; not filename only.',
        'entityGroup': 'useru9285:' + fpo, 'independentUnitVerified': False,
        'identityLimit': 'Intel FPO is a batch code, not a unique serial; different groups do not prove different physical CPUs.',
        'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': sha(SOURCE_TEXT), 'sourceLineNumber': number,
        'sourceUrl': canonical_urls[number], 'postUrl': canonical_urls[number], 'sourceUrls': [canonical_urls[number]],
        'platform': ['ebay', 'pc-watch', 'xfastest'][number - 1], 'postDate': None,
        'sourceDownloadedOriginalConfirmedByUser': True, 'mappingExplicitlyConfirmedByUser': True,
        'sourceConfirmation': 'User explicitly answered: 是，依順序且都是下載原檔',
        'imageToPageMatchVerified': False, 'sourcePagesOpened': False, 'authorNamesRecorded': False,
        'privacyStatus': 'no obvious personal information; independent Claude review pending',
        'visualReviewNotes': {
            1: 'Complete chip inside tray; lower illumination, but285/SRQD4/X513N699 appear clear.',
            2: 'Angled chip on red cloth, published review photograph. Need original-image FPO reading and real-photo assessment.',
            3: 'Chip with Intel cooler; CPU occupies small area. Verify complete marking readability including tentative L448G648; no crop authorized.',
        }[number],
        'existingImageMatches': matched(pairs), 'previousPendingImageMatches': matched(pending_pairs),
        'previousArchivedImageMatches': matched(archive_pairs), 'withinBatchImageMatches': matched(batch_pairs),
        'historicalIdentityMatches': [{'relative': p, 'matchedCode': fpo, 'requiresOriginalVisualConfirmation': True}
                                      for p, entry in historical.items() if fpo in json.dumps(entry)],
        'claudeReviewStatus': 'pending', 'claudeVerdict': None, 'formallyIncludable': False,
        'trainable': False, 'split': None, 'countsAsNewIndependentCpu': None, 'internalProjectUseOnly': True,
    }
    rows.append(row)
    audits.append({'id': row['id'], 'formalPairs': pairs, 'previousPendingPairs': pending_pairs,
                   'previousArchivePairs': archive_pairs, 'batchPairs': batch_pairs})
PENDING.mkdir(parents=True, exist_ok=True)
save_new(OUT / 'review-request.json', {
    'batch': '20261124-user-Ultra9-285', 'utc': datetime.now(timezone.utc).isoformat(),
    'attachments': 3, 'registeredBaselineCount': 1527, 'rootImagesCompared': len(refs),
    'unregisteredRootImages': [], 'priorPendingImagesCompared': len(pending_refs),
    'priorArchivedImagesCompared': len(archive_refs), 'uniqueInputSha256': len({r['sha256'] for r in rows}),
    'baselineSplit': {'path': str(BASE), 'sha256': sha(BASE)}, 'sourceConfirmationStatus': 'confirmed-by-user',
    'claudeReviewStatus': 'pending', 'formalAdmissionAuthorized': False, 'trainingStarted': False, 'rows': rows,
    'oldSameLabelImagesForIdentityReview': [{k: r.get(k) for k in ['path', 'sha256', 'entityGroup', 'split']}
                                          for r in plan['rows'] if r['label'] == 'Ultra 9 285'],
    'filesystemObservation': 'Current formal tree exactly matches1527 registered paths. Earlier12 unregistered originals are outside training root; old audit files preserved. Bridge106-107 were context data only; no moves performed by this task.',
})
save_new(PENDING / 'source_20261124_useru9285_pending.json', rows)
save_new(OUT / 'source-map.json', {'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': sha(SOURCE_TEXT),
                                  'canonicalUrls': canonical_urls, 'mappingConfirmedByUser': True,
                                  'downloadedOriginalConfirmedByUser': True, 'imageToPageMatchVerified': False,
                                  'sourcePagesOpened': False, 'authorNamesRecorded': False})
save_new(OUT / 'similarity-audit.json', {
    'formalCount': len(refs), 'priorPendingCount': len(pending_refs), 'priorArchiveCount': len(archive_refs),
    'allReferencesFreshlyDecoded': True, 'cacheUsed': False,
    'formalComparisons': 3 * len(refs), 'pendingComparisons': 3 * len(pending_refs),
    'archiveComparisons': 3 * len(archive_refs), 'directedBatchComparisons': 6, 'uniqueBatchPairs': 3,
    'threshold': {'sameShaOrNormalizedPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
    'comparisons': audits,
})
save_new(OUT / 'baseline-fingerprints.json', [h for h, _ in refs])
save_new(OUT / 'official-sspec-evidence.json', {'code': 'SRQD4', 'sku': 'Ultra 9 285',
    'retainedOfficialEvidence': official, 'localEvidencePath': str(official_file),
    'localEvidenceSha256': sha(official_file), 'currentTaskBrowsedOfficialPage': False})
save_new(OUT / 'pending-copy-ledger.json', ledger)
assert all(Path(p).is_file() and sha(p) == h for p, h in protected.items()), 'Protected input changed.'
assert current == formal_root_images()
assert read(PENDING / 'source_20261124_useru9285_pending.json') == rows
save_new(OUT / 'preparation-verification.json', {
    'registeredImagesUnchanged': 1527, 'rootImageCount': len(refs), 'unregisteredRootImages': 0,
    'protectedFilesUnchanged': len(protected), 'originalImagesAndSourceTextUnchanged': True,
    'pendingCopies': len(ledger), 'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'imagesCroppedOrRetouched': False, 'filesDeletedOrMoved': False, 'commitOrPushPerformed': False,
    'websitesOpened': False,
})
print(json.dumps({'rows': [{k: r[k] for k in ['id', 'sha256', 'codexPreliminaryReading', 'existingImageMatches',
                  'previousPendingImageMatches', 'previousArchivedImageMatches', 'withinBatchImageMatches',
                  'historicalIdentityMatches', 'stagedPath']} for r in rows],
                  'registered': len(refs), 'priorPending': len(pending_refs), 'priorArchived': len(archive_refs),
                  'protected': len(protected), 'pendingCopies': len(ledger)}, ensure_ascii=True), flush=True)
