"""Admit the four explicitly authorized Ultra 9 285 files, preserving the1527 prefix."""
import copy
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
ARCHIVE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)')
REVIEW = ROOT / 'reports/cpu-user-ultra9-285-review-20261124'
BASE = ROOT / 'models/cpu-vision/runs/20261123-14600-topup/split-plan.json'
DEST = DATA / 'Ultra 9 285/散片'
PENDING = DATA / '_待審_FB/Ultra 9 285'
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha
from PIL import Image, ImageOps


def save_new(name, value):
    with (RUN / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def now():
    return datetime.now(timezone.utc).isoformat()


def root_images():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def check_names(rows):
    assert DEST.is_dir()
    for row in rows:
        target = Path(row['destinationPath'])
        assert target.parent == DEST and target.suffix == Path(row['sourcePath']).suffix
        collisions = [p.name for p in DEST.iterdir() if p.name.casefold() == target.name.casefold()
                      or p.stem.casefold() == target.stem.casefold()]
        assert not collisions, 'Filename conflict; STOP: ' + str(target) + repr(collisions)


def check_protected(snapshot):
    changes = [p for p, expected in snapshot.items() if not Path(p).is_file() or sha(p) != expected]
    assert not changes, 'Protected file changed; STOP: ' + repr(changes[:10])


def bare_groups(rows):
    return {r.get('entityGroup') or r.get('jointGroup') for r in rows
            if r['label'] == 'Ultra 9 285' and Path(r['path']).parent.name == '散片' and r.get('split') is not None}


assert not (RUN / 'admission-plan.json').exists(), 'Existing preflight; inspect before any repeated execution.'
old = read(BASE)
assert len(old['rows']) == 1527 and len(bare_groups(old['rows'])) == 1
request = read(REVIEW / 'review-request.json')
source_json = PENDING / 'source_20261124_useru9285_pending.json'
assert read(source_json) == request['rows']
q = {r['attachmentNumber']: r for r in request['rows']}
c = {r['number']: r for r in read(REVIEW / 'claude-review.json')['rows']}
crop = read(REVIEW / 'claude-crop-03.json')
assert set(q) == set(c) == {1, 2, 3}
assert crop['verdict'] == 'pass-derivative'
assert crop['sha256'] == 'd845de80e73707de50bf2a8ca00081453a1fd43258212d30e37444b0bd353983'
expected_sha = ['5bee7dc99fea4409772f4d044c063e171abbbbdb23006c4a01ddcba3b3c41d61',
                '1e2d2091dd42cf5fe1f610d295115fef0b013930acd703006f2e13054a5e957d',
                'ee89907db6a387a1b822658283d0a1adaabd60068dcb2c0a87b96a1314dfc6ab']
expected_fpo = ['X513N699', 'L503F191', 'L448G648']
rows = []
for index, (number, derived) in enumerate([(1, False), (2, False), (3, False), (3, True)], 1):
    original, claude = q[number], c[number]
    assert original['claudeVerdict'] == original['codexFinalVerdict'] == claude['verdict'] == 'pass'
    assert original['sourceDownloadedOriginalConfirmedByUser'] is True
    assert original['imageToPageMatchVerified'] is False
    reading = {'sku': 'Ultra 9 285', 'sSpec': 'SRQD4', 'fpo': expected_fpo[number - 1]}
    assert original['reviewedReading'] == reading
    assert claude['reading'] == {'model': reading['sku'], 'sspec': reading['sSpec'], 'fpo': reading['fpo']}
    assert original['sha256'] == expected_sha[number - 1]
    source = Path(crop['path'] if derived else original['stagedPath'])
    assert source.parent == PENDING / '散片'
    h, _ = fingerprint(source)
    expected = next(d for d in original['derivedImages'] if d['id'] == crop['id']) if derived else original
    assert all(h[k] == expected[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
    if derived:
        assert crop['parentSha256'] == original['sha256'] == sha(crop['parentPath'])
        assert crop['derivedFrom'] == crop['mustShareSplitWith'] == original['id']
        assert crop['entityGroup'] == original['entityGroup']
        with Image.open(crop['parentPath']) as parent, Image.open(source) as image:
            region = ImageOps.exif_transpose(parent).convert('RGB').crop(tuple(crop['cropBoxXYXY']))
            pixels = ImageOps.exif_transpose(image).convert('RGB')
            assert region.size == pixels.size == (225, 246) and region.tobytes() == pixels.tobytes()
    target = DEST / f'Ultra 9 285_散片_{index:03d}{source.suffix}'
    row = {'id': crop['id'] if derived else original['id'], 'attachmentNumber': number,
           'isDerived': derived, 'label': 'Ultra 9 285', 'targetModel': 'Ultra 9 285',
           'kind': '裸片裁切' if derived else original['kind'], 'storageCategory': '散片',
           'sourcePath': str(source), 'originalInputPath': original['originalPath'],
           'destinationPath': str(target), 'path': str(target), 'file': target.relative_to(DATA).as_posix(),
           **{k: v for k, v in h.items() if k != 'path'},
           'reading': copy.deepcopy(reading), 'entityGroup': original['entityGroup'],
           'identityGroupingBasis': 'Intel full SKU plus FPO', 'independentUnitVerified': False,
           'identityLimit': 'FPO is not a unique serial. Groups are not verified independent physical CPU counts.',
           'countsAsIndependentCpu': False if derived else None, 'countsAsNewIndependentCpu': False if derived else None,
           'sourceUrl': original['sourceUrl'], 'postUrl': original['postUrl'], 'page': original['postUrl'],
           'sourceUrls': original['sourceUrls'], 'platform': original['platform'], 'postDate': None,
           'sourceFile': original['sourceFile'], 'sourceFileSha256': original['sourceFileSha256'],
           'sourceLineNumber': number, 'sourceDownloadedOriginalConfirmedByUser': True,
           'mappingExplicitlyConfirmedByUser': True, 'imageToPageMatchVerified': False,
           'verdict': 'pass-derivative' if derived else 'pass',
           'claudeVerdict': 'pass-derivative' if derived else 'pass', 'claudeReviewStatus': 'reviewed',
           'claudeReviewRecord': str(REVIEW / ('claude-crop-03.json' if derived else 'claude-review.json')),
           'labelEvidence': 'Model, S-spec and FPO independently read by Claude and Codex from original photos.',
           'officialSspec': 'SRQD4', 'officialSspecUrl': original['officialSspecUrl'],
           'decision': 'use', 'split': 'train', 'trainable': True, 'formallyIncludable': True,
           'userAuthorizedAdmission': True, 'trainingExecuted': False, 'internalProjectUseOnly': True,
           'reencodedDuringAdmission': False, 'intendedPurpose': 'existing-class-train-topup'}
    if derived:
        row.update({'derivedFrom': original['id'], 'mustShareSplitWith': original['id'],
                    'derivedFromSourcePath': original['stagedPath'], 'derivedFromPath': rows[2]['destinationPath'],
                    'parentSha256': original['sha256'], 'parentIncludedInRun': True,
                    'cropBoxXYXY': crop['cropBoxXYXY'], 'cropPixelsEqualOriginalRegion': True,
                    'resized': False, 'retouched': False, 'sourceConfirmation': 'confirmed-by-user',
                    'rawClaudeSourceConfirmationWasStale': crop.get('sourceConfirmation') == 'pending'})
    rows.append(row)
check_names(rows)
assert rows[2]['entityGroup'] == rows[3]['entityGroup'] == 'useru9285:L448G648'
current = root_images()
registered = {str(Path(r['path']).resolve()): r for r in old['rows']}
assert len(current) == len(registered) == 1527 and set(registered) == {str(p) for p in current}
paths = set()
for directory in [DATA, ARCHIVE, ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src',
                  ROOT / 'scripts/cpu_vision', ROOT / 'data/cpu-library',
                  *[p for p in (ROOT / 'reports').glob('cpu-user-*') if p.is_dir()]]:
    paths.update(p.resolve() for p in directory.rglob('*') if p.is_file() and RUN not in p.resolve().parents)
paths.add(ROOT / '.cache/cpu-vision/dataset.json')
protected = {str(p): sha(p) for p in sorted(paths)}
save_new('protected-before.json', protected)
save_new('input-records.json', [{'path': str(p), 'sha256': sha(p)} for p in
         [REVIEW / 'review-request.json', REVIEW / 'claude-review.json', REVIEW / 'claude-crop-03.json', source_json]])
refs = []
for index, path in enumerate(current, 1):
    h, thumb = fingerprint(path)
    assert h['sha256'] == registered[str(path)]['sha256'], 'Registered image changed; STOP.'
    refs.append((h, thumb))
    if index % 300 == 0:
        print(json.dumps({'freshFormalImagesDecoded': index, 'total': len(current)}), flush=True)
candidates = {r['id']: fingerprint(r['sourcePath']) for r in rows}
audits = [{'id': r['id'], 'formalPairs': compare(candidates[r['id']], refs),
           'batchPairs': compare(candidates[r['id']], [v for k, v in candidates.items() if k != r['id']])}
          for r in rows]
by_path = {r['sourcePath']: r for r in rows}
by_id = {r['id']: r for r in rows}
hits = [{'id': a['id'], 'scope': scope, **p} for a in audits
        for scope, pairs in [('formal', a['formalPairs']), ('batch', a['batchPairs'])]
        for p in pairs if p['matchesThreshold']]
for hit in hits:
    other = by_path.get(hit['path'])
    hit['expectedAuthorizedDerivativeRelationship'] = hit['scope'] == 'batch' and other is not None and (
        by_id[hit['id']].get('derivedFrom') == other['id'] or other.get('derivedFrom') == hit['id'])
unexpected = [h for h in hits if not h['expectedAuthorizedDerivativeRelationship']]
save_new('dedup-audit.json', {'utc': now(), 'formalCount': 1527, 'candidateCount': 4,
    'allReferencesFreshlyDecoded': True, 'cacheUsed': False, 'formalComparisons': 6108,
    'directedBatchComparisons': 12, 'uniqueBatchPairs': 6,
    'threshold': {'sameShaOrNormalizedPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
    'matches': hits, 'unexpectedMatches': unexpected, 'comparisons': audits})
save_new('latest-formal-fingerprints.json', [h for h, _ in refs])
check_protected(protected)
assert current == root_images()
if unexpected:
    save_new('admission-blocked.json', {'formalAdmissions': 0, 'unexpectedMatches': unexpected})
    raise RuntimeError('Unexpected dedup match; STOP without formal copies.')
baseline = {'path': str(BASE), 'sha256': sha(BASE), 'rows': 1527}
save_new('admission-plan.json', {'utc': now(), 'baseline': baseline, 'rows': rows,
    'authority': 'Current direct user instruction authorizes these four files; bridge data only.',
    'trainingExecuted': False})
check_names(rows)
assert all(sha(r['sourcePath']) == r['sha256'] for r in rows)
assert shutil.disk_usage(DATA).free > 2 * sum(Path(r['sourcePath']).stat().st_size for r in rows)
ledger = []
for index, row in enumerate(rows, 1):
    with Path(row['sourcePath']).open('rb') as a, Path(row['destinationPath']).open('xb') as b:
        shutil.copyfileobj(a, b)
    assert sha(row['destinationPath']) == row['sha256']
    receipt = {'utc': now(), **{k: row[k] for k in ['id', 'sourcePath', 'destinationPath', 'sha256', 'entityGroup', 'split']},
               'exclusiveCreate': True, 'postCopyShaVerified': True, 'bytesCopiedWithoutReencoding': True}
    save_new(f'copy-receipt-{index:02d}.json', receipt); ledger.append(receipt)
manifest = copy.deepcopy(rows)
for row in manifest:
    row['admissionStatus'] = 'admitted-user-authorized'
added = [{'origin': 'new', **r, 'relative': r['file'], 'jointGroup': 'entity:' + r['entityGroup'],
          'reason': 'train-only existing class top-up; frozen1527 prefix unchanged'} for r in manifest]
split = {'planOnly': True, 'trainingExecuted': False, 'baseline': baseline,
         'summary': {'oldRows': 1527, 'newRows': 4, 'newTrain': 4, 'newValidation': 0, 'newTest': 0,
                     'newHoldout': 0, 'oldRowsChanged': 0, 'oldRowsMovedSplit': 0,
                     'registeredTotal': 1531, 'newFpoGroups': 3, 'usableUltra9285BareGroups': 4},
         'rows': copy.deepcopy(old['rows']) + added}
assert split['rows'][:1527] == old['rows'] and len(split['rows']) == 1531
assert len(bare_groups(split['rows'])) == 4
save_new('manifest-topup.json', manifest); save_new('split-plan.json', split); save_new('copy-ledger.json', ledger)
check_protected(protected)
assert sha(BASE) == baseline['sha256']
assert read(RUN / 'split-plan.json')['rows'][:1527] == read(BASE)['rows']
assert {str(p) for p in root_images()} == {str(Path(r['path']).resolve()) for r in split['rows']}
assert all(sha(r['path']) == r['sha256'] for r in split['rows'])
for row in manifest:
    h, _ = fingerprint(row['path'])
    assert all(h[k] == row[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
assert manifest[3]['derivedFrom'] == manifest[3]['mustShareSplitWith'] == manifest[2]['id']
assert manifest[3]['entityGroup'] == manifest[2]['entityGroup'] and manifest[3]['split'] == manifest[2]['split'] == 'train'
save_new('admission-complete.json', {'utc': now(), 'formalCopies': 4, 'originals': 3, 'derivatives': 1,
    'registeredFormalTotal': 1531, 'prefix1527ExactlyEqual': True, 'protectedFilesUnchanged': len(protected),
    'dedupUnexpectedMatches': len(unexpected), 'allNewSplits': 'train',
    'usableUltra9285BareGroups': 4, 'oldUsableBareGroups': 1, 'newFpoGroups': 3,
    'verifiedNewPhysicalCpuCount': None, 'allIndependentUnitVerifiedFalse': True,
    'trainingExecuted': False, 'packagesInstalled': False, 'commitOrPushPerformed': False,
    'filesDeletedOrMoved': False, 'pendingOriginalsUnchanged': True, 'oldRunsModelsAndWebsiteUnchanged': True,
    'copies': ledger})
print(json.dumps({'admission': 'complete', 'registeredTotal': 1531, 'prefix1527ExactlyEqual': True,
                  'protectedFilesUnchanged': len(protected), 'usableBareGroups': 4,
                  'dedupUnexpectedMatches': len(unexpected), 'copies': ledger}, ensure_ascii=True), flush=True)
