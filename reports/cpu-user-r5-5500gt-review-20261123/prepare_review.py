"""Prepare six user originals for local review; preserve source folder and old data."""
from pathlib import Path
from datetime import datetime, timezone
from urllib.parse import urlsplit, urlunsplit
import sys, re, json, shutil
sys.dont_write_bytecode = True
OUT = Path(__file__).resolve().parent
REPO = OUT.parents[1]
LIB = OUT.parent / 'cpu-user-13900kf-review-20261122'
sys.path.insert(0, str(LIB))
from review_fingerprints import read, sha, fingerprint, compare, load_baseline

DATA = Path('C:/Users/leo20/Desktop/cpu\u8a13\u7df4')
INPUT = Path('C:/Users/leo20/Desktop/\u65b0\u589e\u8cc7\u6599\u593e (2)/R5 5500GT')
SOURCE_TEXT = INPUT / '\u5716\u7247\u4f86\u6e90.txt'
PENDING = DATA / '_\u5f85\u5be9_FB' / 'R5-5500GT'
OPN_URL = 'https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen/ryzen-5000-series/amd-ryzen-5-5500gt.html'
# Number = user attachment display order, not source TXT line number.
CONFIG = [
    (1, 's-l1603.webp', 4, '2347SUS', '9ABL720X30058', '\u6563\u7247', False),
    (2, 's-l1604.webp', 6, '2523SUS', '9AMM271R50312', '\u76d2\u88dd\u958b\u7a97\uff0f\u5f85\u5b9a', False),
    (3, 'MIsUh76.jpg', 5, '2349SUS', '9ACF517M40258', '\u76d2\u88dd\u958b\u7a97\uff0f\u5f85\u5b9a', False),
    (4, 's-l1600.webp', 1, '2349SUS', '9ABM246X30013', '\u6563\u7247', True),
    (5, 's-l1601.webp', 2, '2349SUS', '9ABM246X30013', '\u6563\u7247', True),
    (6, 's-l1602.webp', 3, None, None, '\u6563\u7247', False),
]

def save_new(path, value):
    with path.open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')

def norm(s):
    return re.sub('[^A-Z0-9]', '', s.upper())

def canonical(url):
    p = urlsplit(url)
    return urlunsplit((p.scheme, p.netloc, p.path, '', ''))

assert not (OUT / 'review-request.json').exists()
source_hashes = {str(p): sha(p) for p in INPUT.iterdir() if p.is_file()}
links = {}
for line in SOURCE_TEXT.read_text(encoding='utf-8-sig').splitlines():
    m = re.match(r'\s*(\d+)\.(.*)', line)
    if m:
        links[int(m.group(1))] = [canonical(u) for u in re.findall(r'https?://\S+', m.group(2))]
assert set(links) == set(range(1, 7))
baseline, baseline_audit = load_baseline(LIB, REPO, DATA)
prior_refs = []
prior = read(LIB / 'review-request.json')
for r in prior['rows']:
    prior_refs.append(fingerprint(r['originalPath']))
    for d in r.get('derivedImages', []):
        prior_refs.append(fingerprint(d['path']))
history = read(REPO / '.cache/cpu-topup2-20261122/existing-identity-text.json')
historical_refs = [(rel, norm(' '.join(values))) for rel, values in history.items()]
rows = []
batch_refs = []
pair_audits = []
for number, name, source_number, fpo, serial, kind, privacy_pending in CONFIG:
    original = INPUT / name
    candidate = fingerprint(original)
    h = candidate[0]
    old_pairs = compare(candidate, baseline)
    prior_pairs = compare(candidate, prior_refs)
    batch_pairs = compare(candidate, batch_refs)
    old_matches = [x for x in old_pairs if x['matchesThreshold']]
    prior_matches = [x for x in prior_pairs if x['matchesThreshold']]
    batch_matches = [x for x in batch_pairs if x['matchesThreshold']]
    identity_matches = []
    for rel, text in historical_refs:
        fields = [k for k, value in [('fpo', fpo), ('serial', serial)] if value and value in text]
        if fields:
            identity_matches.append({'path': rel, 'matchedFields': fields, 'requiresOriginalReview': True})
    batch_fpo_matches = [r['attachmentNumber'] for r in rows if fpo and r['codexPreliminaryFpo'] == fpo]
    batch_serial_matches = [r['attachmentNumber'] for r in rows if serial and r['codexPreliminarySerial'] == serial]
    staged = None
    # Possible seller/account watermarks remain only in the user's source folder.
    if not privacy_pending:
        folder = PENDING / '\u6563\u7247' if kind == '\u6563\u7247' else PENDING
        dest = folder / ('user_20261123_5500gt_%02d_%s%s' % (number, h['sha256'][:10], original.suffix))
        assert DATA.resolve() in dest.resolve().parents and not dest.exists()
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original, dest)
        assert sha(dest) == h['sha256']
        staged = str(dest)
    urls = links[source_number]
    source_url = next((u for u in urls if 'ptt.cc/' in u), urls[0])
    entity = next((r['entityGroup'] for r in rows if fpo and r['codexPreliminaryFpo'] == fpo),
                  'user5500gt:' + (fpo or 'unread-06'))
    row = {
        'id': 'user5500gt-%02d' % number, 'attachmentNumber': number, 'fileName': name,
        'targetModel': 'R5-5500GT', 'kind': kind,
        'originalPath': str(original), 'reviewPath': staged or str(original), 'stagedPath': staged,
        'originalBytesUnmodified': True, 'userOriginalFolderUnmodified': True,
        **{k: v for k, v in h.items() if k != 'path'},
        'codexPreliminaryReading': 'AMD Ryzen 5 5500GT / 100-000001489' + (' / ' + fpo if fpo else ' / FPO and serial not reliably transcribed'),
        'codexPreliminaryFpo': fpo, 'codexPreliminarySerial': serial,
        'readingStatus': 'preliminary; independent Claude review required; no guessed identifiers for image6',
        'officialOpn': '100-000001489', 'officialOpnUrl': OPN_URL,
        'labelEvidence': 'visible full model text and chip OPN; not inferred from filename alone',
        'sourceFile': str(SOURCE_TEXT), 'sourceFileSha256': source_hashes[str(SOURCE_TEXT)],
        'sourceLineNumber': source_number, 'postUrl': source_url, 'sourceUrls': urls, 'postDate': None,
        'mappingExplicitlyConfirmedByUser': True, 'sourceDownloadedOriginalConfirmedByUser': True,
        'sourceConfirmation': 'User answered yes to both exact source-line mapping and downloaded unmodified-original questions in this chat.',
        'imageToPageMatchVerified': False, 'sourceStatus': 'user-confirmed; no image-to-page machine verification',
        'privacyStatus': 'pending-possible-seller-account-watermark' if privacy_pending else 'no-obvious-face-name-phone-address-account-in-image',
        'privacyNote': 'Original source-folder view only; do not transcribe watermark text or crop/remove it.' if privacy_pending else None,
        'existingImageMatches': old_matches, 'previousUserBatchMatches': prior_matches,
        'withinBatchImageMatches': batch_matches, 'historicalIdentityMatches': identity_matches,
        'withinBatchFpoMatches': batch_fpo_matches, 'withinBatchSerialMatches': batch_serial_matches,
        'entityGroup': entity, 'countsAsNewIndependentCpu': False if batch_fpo_matches or batch_matches else None,
        'identityLimit': 'Historical identity readings incomplete. Same FPO conservatively grouped per user rule; distinct recorded serials may indicate distinct CPUs and are retained, not erased. Grouping is not proof of identical CPUs.',
        'claudeReviewStatus': 'pending', 'claudeVerdict': None,
        'formallyIncludable': False, 'independentUnitVerified': False, 'trainable': False, 'split': None,
    }
    rows.append(row)
    pair_audits.append({'id': row['id'], 'existingPairs': old_pairs, 'priorBatchPairs': prior_pairs, 'currentBatchPairs': batch_pairs})
    batch_refs.append(candidate)

old_related = [r[0] for r in baseline if Path(r[0]['path']).relative_to(DATA).parts[0] == 'R5-5500GT']
request = {'batch': '20261123-user-R5-5500GT', 'createdUtc': datetime.now(timezone.utc).isoformat(),
           'attachments': len(rows), 'existingImagesCompared': len(baseline), 'priorUserBatchImagesCompared': len(prior_refs),
           'sourceMappingAndOriginalDownloadConfirmedByUser': True,
           'claudeReviewStatus': 'pending', 'rows': rows,
           'historicalSameModelImagesForIdentityReview': old_related,
           'historicalIdentityReviewInstruction': 'Please read old-image FPO/serials to compare with new candidates. Save new readings in this new report only; do not modify old files/runs or split.'}
save_new(OUT / 'review-request.json', request)
save_new(OUT / 'similarity-audit.json', {'baseline': baseline_audit, 'threshold': {'dhashMax': 8, 'mae24LessThan': 18}, 'comparisons': pair_audits})
save_new(OUT / 'source-map.json', {'sourceTextPath': str(SOURCE_TEXT), 'sourceTextSha256': source_hashes[str(SOURCE_TEXT)], 'userConfirmed': True, 'sourceLines': links, 'rows': [{'attachmentNumber': r['attachmentNumber'], 'fileName': r['fileName'], 'sourceLine': r['sourceLineNumber'], 'sourceUrls': r['sourceUrls']} for r in rows], 'noPosterNamesRecorded': True})
save_new(OUT / 'official-opn-evidence.json', {'code': '100-000001489', 'sku': 'R5-5500GT', 'url': OPN_URL, 'verifiedField': 'Product ID Tray', 'retrievedUserLocalDate': '2026-11-23'})
save_new(PENDING / 'source_20261123_user5500gt_pending.json', rows)
assert all(sha(Path(p)) == expected for p, expected in source_hashes.items())
assert all(sha(h['path']) == h['sha256'] for h, _ in baseline)
save_new(OUT / 'preparation-verification.json', {'sourceFilesUnchanged': len(source_hashes), 'oldDatasetImagesUnchanged': 1502,
    'attachments': len(rows), 'stagedUnmodifiedImages': sum(r['stagedPath'] is not None for r in rows),
    'privacyPendingSourceOnly': [4, 5], 'formalAdmissions': 0, 'trainingStarted': False, 'packagesInstalled': False,
    'imagesCroppedOrEdited': False, 'commitOrPushPerformed': False, 'sellerNamesRecorded': False})
print(json.dumps({'oldSameModelImagesForClaude': len(old_related), 'rows': [{'number': r['attachmentNumber'], 'file': r['fileName'],
     'existingImageMatches': len(r['existingImageMatches']), 'batchImageMatches': r['withinBatchImageMatches'],
     'historicalIdentityMatches': r['historicalIdentityMatches'], 'sameFpoInputs': r['withinBatchFpoMatches'],
     'sameSerialInputs': r['withinBatchSerialMatches'], 'staged': bool(r['stagedPath'])} for r in rows]}, ensure_ascii=True, indent=2))
