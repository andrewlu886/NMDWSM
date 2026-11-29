"""Prepare user-supplied i7 photos for independent review; never admit or train."""
import copy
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
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha

DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
SOURCE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)/i7-13700KF')
SOURCE_TEXT = SOURCE / '圖片來源.txt'
PENDING = DATA / '_待審_FB/i7-13700KF'
BASE = ROOT / 'models/cpu-vision/runs/20261123-5500gt-topup/split-plan.json'
OPN_URL = 'https://www.intel.com/content/www/us/en/products/sku/230489/intel-core-i713700kf-processor-30m-cache-up-to-5-40-ghz/ordering.html'
INPUTS = [SOURCE / '1.jpg', SOURCE / '2.jpg', SOURCE / '3.webp', SOURCE / '4.webp',
          SOURCE / '5.webp', SOURCE / '6.webp',
          Path('C:/Users/leo20/AppData/Local/Temp/codex-clipboard-f1054525-9a24-43aa-a2f8-189a72a94e52.webp')]
FPOS = ['X233K566', 'X235K465', 'X322M042', 'X320M088', 'X250L121', 'X235H281', 'X235H281']
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


def save_new(path, data):
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def data_images():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


assert not (OUT / 'review-request.json').exists(), 'Review already prepared; do not overwrite.'
assert not PENDING.exists(), 'Pending folder already exists; inspect rather than overwrite.'
urls = {int(n): u for n, u in re.findall(r'(?m)^\s*(\d+)\.\s*(https?://\S+)', SOURCE_TEXT.read_text(encoding='utf-8-sig'))}
assert set(urls) == set(range(1, 7))
canonical_urls = {}
for number, url in urls.items():
    parts = urlsplit(url)
    canonical_urls[number] = urlunsplit((parts.scheme, parts.netloc, parts.path, '', '')) if 'ebay.com' in parts.netloc else url
input_hashes = {str(p): sha(p) for p in [*INPUTS, SOURCE_TEXT]}
baseline_plan = read(BASE)
assert len(baseline_plan['rows']) == 1517
registered = {str(Path(r['path']).resolve()): r for r in baseline_plan['rows']}
current = data_images()
assert set(registered).issubset({str(p) for p in current})
extras = [p for p in current if str(p) not in registered]
protected_paths = set(current)
for root in [ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src', ROOT / 'scripts/cpu_vision',
             DATA / '_待審_FB', ROOT / 'reports/cpu-user-13900kf-review-20261122',
             ROOT / 'reports/cpu-user-r5-5500gt-review-20261123', SOURCE]:
    protected_paths.update(p.resolve() for p in root.rglob('*') if p.is_file())
protected_paths.add(INPUTS[-1].resolve())
protected = {str(p): sha(p) for p in sorted(protected_paths)}
save_new(OUT / 'protected-before.json', protected)

baseline = []
for i, path in enumerate(current):
    h, thumbnail = fingerprint(path)
    if str(path) in registered:
        assert h['sha256'] == registered[str(path)]['sha256'], 'Registered source changed; stop.'
    baseline.append((h, thumbnail))
    if (i + 1) % 300 == 0:
        print(json.dumps({'rootImagesFreshlyDecoded': i + 1, 'total': len(current)}), flush=True)
input_prints = [fingerprint(p) for p in INPUTS]
identity_file = ROOT / '.cache/cpu-topup2-20261122/existing-identity-text.json'
identity_data = read(identity_file) if identity_file.exists() else {}
historical_codes = {}
for code in sorted(set(FPOS)):
    historical_codes[code] = [{'relative': path, 'matchedCode': code, 'requiresOriginalVisualConfirmation': True}
                              for path, entry in identity_data.items() if code in json.dumps(entry, ensure_ascii=False)]

rows, audits, staged_by_sha = [], [], {}
for number, ((h, thumbnail), source, fpo) in enumerate(zip(input_prints, INPUTS, FPOS), 1):
    candidate = (h, thumbnail)
    pairs = compare(candidate, baseline)
    previous_pairs = compare(candidate, input_prints[:number - 1])
    matches = [p for p in pairs if p['matchesThreshold']]
    batch_matches = [p for p in previous_pairs if p['matchesThreshold']]
    duplicate_of = next((r['attachmentNumber'] for r in rows if r['sha256'] == h['sha256']), None)
    exact_old = any(p['shaMatch'] or p['pixelMatch'] for p in matches)
    watermark_pending = number in [1, 5]
    staged = staged_by_sha.get(h['sha256'])
    if not staged and not watermark_pending and not exact_old:
        folder = PENDING / '散片'
        folder.mkdir(parents=True, exist_ok=True)
        destination = folder / f'user_20261123_13700kf_{number:02d}_{h["sha256"][:10]}{source.suffix}'
        assert not destination.exists()
        with source.open('rb') as a, destination.open('xb') as b:
            shutil.copyfileobj(a, b)
        assert sha(destination) == h['sha256']
        staged = str(destination)
        staged_by_sha[h['sha256']] = staged
    source_number = min(number, 6)
    row = {
        'id': f'user13700kf-{number:02d}', 'attachmentNumber': number, 'fileName': source.name,
        'targetModel': 'i7-13700KF', 'kind': '散片實拍' if number != 4 else '裝機狀態散片實拍',
        'originalPath': str(source), 'reviewPath': staged or str(source), 'stagedPath': staged,
        **{k: v for k, v in h.items() if k != 'path'},
        'originalBytesUnmodified': True, 'sourceFolderUnmodified': True,
        'codexPreliminaryReading': {'sku': 'i7-13700KF', 'sSpec': 'SRMB9', 'fpo': fpo},
        'readingStatus': 'preliminary; independent Claude original-image review required',
        'officialSspec': 'SRMB9', 'officialSspecUrl': OPN_URL,
        'labelEvidence': 'Visible complete SKU and S-spec, plus Intel official ordering page; not filename-only.',
        'entityGroup': 'user13700kf:' + fpo,
        'identityLimit': 'Intel FPO is not a unique serial. Same full SKU+FPO conservatively grouped; no new independent CPU claim from different FPO or missing historical matches.',
        'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': input_hashes[str(SOURCE_TEXT)],
        'sourceLineNumber': source_number, 'postUrl': canonical_urls[source_number],
        'sourceUrls': [canonical_urls[source_number]], 'postDate': None,
        'sourceDownloadedOriginalConfirmedByUser': None, 'mappingExplicitlyConfirmedByUser': False,
        'sourceStatus': 'URL supplied; filename/source-number mapping inferred; user confirmation pending',
        'imageToPageMatchVerified': False,
        'sourceMappingBasis': 'same numbered filename/source line' if number <= 6 else 'exact SHA/pixel duplicate of attachment6; same tentative source',
        'privacyStatus': 'pending-corner-watermark-classification; source-only' if watermark_pending else 'no-obvious-face-name-phone-address-account-in-image',
        'watermarkReviewNote': 'Check whether a publisher/shop logo or account name; do not transcribe watermark text, crop, or retouch.' if watermark_pending else None,
        'existingImageMatches': matches, 'withinBatchImageMatches': batch_matches,
        'duplicateOfAttachment': duplicate_of,
        'historicalIdentityMatches': historical_codes[fpo],
        'claudeReviewStatus': 'pending', 'claudeVerdict': None,
        'formallyIncludable': False, 'trainable': False, 'split': None,
        'independentUnitVerified': False, 'countsAsNewIndependentCpu': False if duplicate_of else None,
    }
    rows.append(row)
    audits.append({'id': row['id'], 'rootImagePairs': pairs, 'previousInputPairs': previous_pairs})

old_related = [r for r in baseline_plan['rows'] if r['label'] == 'i7-13700KF']
request = {
    'batch': '20261123-user-i7-13700KF', 'utc': datetime.now(timezone.utc).isoformat(),
    'attachments': 7, 'uniqueInputSha256': len({r['sha256'] for r in rows}),
    'registeredBaselineCount': 1517, 'rootImagesCompared': len(baseline),
    'unregisteredRootImages': [{'path': str(p), 'sha256': sha(p), 'admissionStatus': 'not-in-current-split-plan; left untouched'} for p in extras],
    'baselineSplit': {'path': str(BASE), 'sha256': sha(BASE)},
    'claudeReviewStatus': 'pending', 'sourceConfirmationStatus': 'pending-user-answer', 'rows': rows,
    'oldSameLabelImagesForIdentityReview': [{k: r.get(k) for k in ['path', 'sha256', 'split', 'label']} for r in old_related],
    'oldIdentityInstruction': 'Compare readable full FPOs as needed; do not change old image labels, grouping, split or files.',
}
PENDING.mkdir(parents=True, exist_ok=True)
save_new(OUT / 'review-request.json', request)
save_new(PENDING / 'source_20261123_user13700kf_pending.json', rows)
save_new(OUT / 'similarity-audit.json', {'registeredBaselineCount': 1517, 'rootImagesCompared': len(baseline),
                                      'allFreshlyDecoded': True, 'cacheUsed': False,
                                      'threshold': {'exactShaOrPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
                                      'comparisons': audits})
save_new(OUT / 'baseline-fingerprints.json', [h for h, _ in baseline])
save_new(OUT / 'source-map.json', {'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': input_hashes[str(SOURCE_TEXT)],
                                  'mappingStatus': 'inferred; awaiting explicit user confirmation',
                                  'sourceUrlsByFileNumber': canonical_urls, 'duplicateAttachment7UsesSource6': True,
                                  'authorNamesRecorded': False})
save_new(OUT / 'official-sspec-evidence.json', {'code': 'SRMB9', 'sku': 'i7-13700KF', 'url': OPN_URL,
                                             'stepping': 'B0', 'verifiedLocalDate': '2026-11-23',
                                             'officialOrderingEntries': ['CM8071504820706', 'BX8071513700KF', 'BXC8071513700KF']})
assert all(sha(path) == expected for path, expected in input_hashes.items())
assert all(sha(path) == expected for path, expected in protected.items())
assert current == data_images()
assert read(PENDING / 'source_20261123_user13700kf_pending.json') == read(OUT / 'review-request.json')['rows']
save_new(OUT / 'preparation-verification.json', {
    'originalAttachmentFilesUnchanged': 7, 'sourceTextUnchanged': True,
    'registered1517ImagesUnchanged': True, 'allExistingRootImagesUnchanged': len(baseline),
    'unregisteredRootImagesLeftUntouched': len(extras), 'protectedFileCount': len(protected),
    'allProtectedFilesUnchanged': True, 'uniquePendingCopies': len(staged_by_sha),
    'sourceOnlyWatermarkAttachments': [1, 5], 'attachment7ExactDuplicateOf6': True,
    'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'imagesCroppedOrRetouched': False, 'commitOrPushPerformed': False,
})
print(json.dumps({'rows': [{'number': r['attachmentNumber'], 'fpo': r['codexPreliminaryReading']['fpo'],
                           'oldImageMatches': r['existingImageMatches'], 'batchMatches': r['withinBatchImageMatches'],
                           'historicalIdentityMatches': r['historicalIdentityMatches'],
                           'staged': bool(r['stagedPath'])} for r in rows],
                  'rootImagesCompared': len(baseline), 'unregisteredExtra': len(extras),
                  'uniquePendingCopies': len(staged_by_sha)}, ensure_ascii=True), flush=True)
