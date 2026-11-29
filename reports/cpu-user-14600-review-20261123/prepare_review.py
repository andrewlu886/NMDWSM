"""Stage five user-confirmed i5-14600 images for independent review, without admission."""
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha

DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
SOURCE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)/i5-14600')
SOURCE_TEXT = SOURCE / '圖片來源.txt'
PENDING = DATA / '_待審_FB/i5-14600'
BASE = ROOT / 'models/cpu-vision/runs/20261123-13700kf-topup/split-plan.json'
INPUTS = [SOURCE / name for name in ['1.webp', '2.jpg', '3.jpg', '4.jpg', '5.jpg']]
FPOS = ['L544F676', 'L341E237', 'L339E634', 'X405Q336', 'X530F152']
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


def save_new(path, value):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def root_images():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file()
                  and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


assert not (OUT / 'review-request.json').exists(), 'Existing review must not be overwritten.'
assert not PENDING.exists(), 'Existing pending folder must be inspected, not overwritten.'
urls = {int(n): u for n, u in re.findall(r'(?m)^\s*(\d+)\.\s*(https?://\S+)',
                                       SOURCE_TEXT.read_text(encoding='utf-8-sig'))}
assert set(urls) == set(range(1, 6))
input_hashes = {str(p): sha(p) for p in [*INPUTS, SOURCE_TEXT]}
plan = read(BASE)
registered = {str(Path(r['path']).resolve()): r for r in plan['rows']}
assert len(plan['rows']) == len(registered) == 1522
current = root_images()
assert set(registered) <= {str(p) for p in current}, 'Registered images missing; stop.'
extras = [p for p in current if str(p) not in registered]
previous_pending = sorted(p.resolve() for p in (DATA / '_待審_FB').rglob('*')
                          if p.is_file() and p.suffix.lower() in EXTENSIONS)

protected_paths = set(current)
for directory in [DATA, SOURCE, ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src',
                  ROOT / 'scripts/cpu_vision', ROOT / 'data/cpu-library',
                  ROOT / 'reports/cpu-user-13900kf-review-20261122',
                  ROOT / 'reports/cpu-user-r5-5500gt-review-20261123',
                  ROOT / 'reports/cpu-user-13700kf-review-20261123']:
    protected_paths.update(p.resolve() for p in directory.rglob('*') if p.is_file())
protected = {str(p): sha(p) for p in sorted(protected_paths)}
save_new(OUT / 'protected-before.json', protected)

baseline = []
for i, path in enumerate(current, 1):
    h, thumb = fingerprint(path)
    if str(path) in registered:
        assert h['sha256'] == registered[str(path)]['sha256'], 'Registered input changed; stop.'
    baseline.append((h, thumb))
    if i % 300 == 0:
        print(json.dumps({'rootImagesFreshlyDecoded': i, 'total': len(current)}), flush=True)
prior_refs = [fingerprint(p) for p in previous_pending]
candidate_refs = [fingerprint(p) for p in INPUTS]
old_identity = ROOT / '.cache/cpu-topup2-20261122/existing-identity-text.json'
old_identity_data = read(old_identity) if old_identity.exists() else {}
official_path = ROOT / 'reports/cpu-vision-official-codes-20261122/official-codes-by-model.json'
official = read(official_path)['i5-14600']
assert any(x['code'] == 'SRN44' for x in official)
official_url = next(x['url'] for x in official if x['code'] == 'SRN44')

rows, audits, ledger = [], [], []
for number, (source, candidate, fpo) in enumerate(zip(INPUTS, candidate_refs, FPOS), 1):
    h, _ = candidate
    pairs = compare(candidate, baseline)
    prior_pairs = compare(candidate, prior_refs)
    batch_pairs = compare(candidate, [v for i, v in enumerate(candidate_refs, 1) if i != number])
    matches = [p for p in pairs if p['matchesThreshold']]
    prior_matches = [p for p in prior_pairs if p['matchesThreshold']]
    batch_matches = [p for p in batch_pairs if p['matchesThreshold']]
    exact_duplicate = any(p['shaMatch'] or p['pixelMatch'] for p in matches + prior_matches)
    staged = None
    if not exact_duplicate:
        folder = PENDING / '散片'
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f'user_20261123_14600_{number:02d}_{h["sha256"][:10]}{source.suffix}'
        with source.open('rb') as a, dest.open('xb') as b:
            shutil.copyfileobj(a, b)
        assert sha(dest) == h['sha256']
        staged = str(dest)
        ledger.append({'id': f'user14600-{number:02d}', 'sourcePath': str(source),
                       'pendingPath': staged, 'sha256': h['sha256'], 'exclusiveCreate': True,
                       'reencoded': False, 'postCopyShaVerified': True})
    history = [{'relative': relative, 'matchedCode': fpo, 'requiresOriginalVisualConfirmation': True}
               for relative, entry in old_identity_data.items() if fpo in json.dumps(entry)]
    row = {
        'id': f'user14600-{number:02d}', 'attachmentNumber': number, 'fileName': source.name,
        'targetModel': 'i5-14600', 'kind': '散片', 'originalPath': str(source),
        'reviewPath': staged or str(source), 'stagedPath': staged,
        **{k: v for k, v in h.items() if k != 'path'},
        'originalBytesUnmodified': True, 'sourceFolderUnmodified': True,
        'codexPreliminaryReading': {'sku': 'i5-14600', 'sSpec': 'SRN44', 'fpo': fpo},
        'readingStatus': 'preliminary; independent original-image review pending',
        'officialSspec': 'SRN44', 'officialSspecUrl': official_url,
        'labelEvidence': 'Visible complete model and S-spec; retained official Intel ordering evidence; not filename only.',
        'entityGroup': 'user14600:' + fpo,
        'identityLimit': 'Intel FPO is a batch identifier, not a unique unit serial; independent CPU count unverified.',
        'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': input_hashes[str(SOURCE_TEXT)],
        'sourceLineNumber': number, 'sourceUrl': urls[number], 'postUrl': urls[number],
        'sourceUrls': [urls[number]], 'postDate': None,
        'platform': ['shop.by', 'yahoo-fleamarket', 'yahoo-fleamarket', 'njuskalo', 'facebook'][number - 1],
        'sourceDownloadedOriginalConfirmedByUser': True, 'mappingExplicitlyConfirmedByUser': True,
        'sourceConfirmation': 'User explicitly answered: 是，依順序且都是下載原檔',
        'sourceStatus': 'user confirmed mapping and downloaded original; image-to-page match unverified',
        'imageToPageMatchVerified': False, 'sourcePagesOpened': False, 'authorNamesRecorded': False,
        'privacyStatus': 'no obvious personal information; independent Claude check pending',
        'visualReviewNotes': {
            1: 'Clean product-style background; source is a retailer/aggregator. Check real-photo versus template illustration.',
            2: 'Model and S-spec are readable; inspect complete FPO and image authenticity.',
            3: 'Used chip with lower heat-spreader scratches; markings appear readable.',
            4: 'Smaller chip within tray, reflections and lower PCB edge partly out of frame; zoom original. FPO preliminary X405Q336 (Q needs confirmation).',
            5: 'Right PCB edge partly out of frame; inspect background text for personal information without transcribing it. No Facebook access needed.',
        }[number],
        'existingImageMatches': matches, 'previousPendingImageMatches': prior_matches,
        'withinBatchImageMatches': batch_matches, 'historicalIdentityMatches': history,
        'claudeReviewStatus': 'pending', 'claudeVerdict': None,
        'formallyIncludable': False, 'trainable': False, 'split': None,
        'independentUnitVerified': False, 'countsAsNewIndependentCpu': None,
        'internalProjectUseOnly': True,
    }
    rows.append(row)
    audits.append({'id': row['id'], 'rootImagePairs': pairs, 'previousPendingPairs': prior_pairs,
                   'batchPairs': batch_pairs})

PENDING.mkdir(parents=True, exist_ok=True)
save_new(OUT / 'review-request.json', {
    'batch': '20261123-user-i5-14600', 'utc': datetime.now(timezone.utc).isoformat(),
    'attachments': 5, 'registeredBaselineCount': 1522, 'rootImagesCompared': len(baseline),
    'priorPendingImagesCompared': len(prior_refs), 'uniqueInputSha256': len({r['sha256'] for r in rows}),
    'unregisteredRootImages': [{'path': str(p), 'sha256': sha(p)} for p in extras],
    'baselineSplit': {'path': str(BASE), 'sha256': sha(BASE)},
    'sourceConfirmationStatus': 'confirmed-by-user', 'claudeReviewStatus': 'pending',
    'formalAdmissionAuthorized': False, 'trainingStarted': False, 'rows': rows,
    'oldSameLabelImagesForIdentityReview': [{k: r.get(k) for k in ['path', 'sha256', 'entityGroup', 'split']}
                                           for r in plan['rows'] if r['label'] == 'i5-14600'],
})
save_new(PENDING / 'source_20261123_user14600_pending.json', rows)
save_new(OUT / 'similarity-audit.json', {
    'registeredBaselineCount': 1522, 'rootImagesCompared': len(baseline),
    'priorPendingImagesCompared': len(prior_refs), 'allReferencesFreshlyDecoded': True, 'cacheUsed': False,
    'rootComparisons': 5 * len(baseline), 'priorPendingComparisons': 5 * len(prior_refs),
    'directedBatchComparisons': 20, 'uniqueBatchPairs': 10,
    'threshold': {'sameShaOrNormalizedPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
    'comparisons': audits,
})
save_new(OUT / 'baseline-fingerprints.json', [h for h, _ in baseline])
save_new(OUT / 'source-map.json', {'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': input_hashes[str(SOURCE_TEXT)],
                                  'mappingStatus': 'confirmed-by-user', 'sourceUrlsByFileNumber': urls,
                                  'downloadedOriginalConfirmedByUser': True,
                                  'imageToPageMatchVerified': False, 'sourcePagesOpened': False,
                                  'authorNamesRecorded': False})
save_new(OUT / 'official-sspec-evidence.json', {
    'code': 'SRN44', 'sku': 'i5-14600', 'retainedOfficialEvidence': official,
    'localEvidencePath': str(official_path), 'localEvidenceSha256': sha(official_path),
    'currentTaskBrowsedOfficialPage': False,
})
save_new(OUT / 'pending-copy-ledger.json', ledger)
assert all(sha(p) == h for p, h in input_hashes.items())
assert all(sha(p) == h for p, h in protected.items())
assert current == root_images()
assert read(PENDING / 'source_20261123_user14600_pending.json') == rows
save_new(OUT / 'preparation-verification.json', {
    'originalInputImagesUnchanged': 5, 'sourceTextUnchanged': True,
    'registeredImagesUnchanged': 1522, 'rootImagesUnchanged': len(baseline), 'unregisteredImagesUntouched': len(extras),
    'protectedFileCount': len(protected), 'allProtectedFilesUnchanged': True,
    'pendingCopies': len(ledger), 'formalAdmissions': 0, 'trainingStarted': False,
    'packagesInstalled': False, 'imagesCroppedOrRetouched': False,
    'filesDeletedOrMoved': False, 'commitOrPushPerformed': False, 'websitesOpened': False,
})
print(json.dumps({'rows': [{'number': r['attachmentNumber'], 'fpo': r['codexPreliminaryReading']['fpo'],
                            'sha256': r['sha256'], 'oldMatches': r['existingImageMatches'],
                            'priorPendingMatches': r['previousPendingImageMatches'],
                            'batchMatches': r['withinBatchImageMatches'],
                            'historicalIdentityMatches': r['historicalIdentityMatches'],
                            'staged': bool(r['stagedPath'])} for r in rows],
                   'registered': 1522, 'rootCompared': len(baseline), 'protected': len(protected),
                   'priorPendingCompared': len(prior_refs), 'copies': len(ledger)}, ensure_ascii=True), flush=True)
