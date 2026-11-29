"""User-authorized five-original i5-14600 top-up. No training or old-file mutation."""
import argparse
import copy
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
REVIEW = ROOT / 'reports/cpu-user-14600-review-20261123'
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
SOURCE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)/i5-14600')
SOURCE_JSON = DATA / '_待審_FB/i5-14600/source_20261123_user14600_pending.json'
BASE = ROOT / 'models/cpu-vision/runs/20261123-13700kf-topup/split-plan.json'
DEST = DATA / 'i5-14600/散片'
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
EXPECTED = [
    ('L544F676', 'c260234392ae9a0bf42ad43392f214b07dbc89c298daa46809657bd8aa88d1f2', '.webp'),
    ('L341E237', '19f83b4556e12f14071c7b017237ef525b254cc64832208cdb2ca138d712e2ee', '.jpg'),
    ('L339E634', 'd54684c813315204c61a78a2ff655798a19e124db6b1e248c679f0495446c464', '.jpg'),
    ('X405Q336', 'a3e3de6d7396a47bd957c3c852365933ff71890cff3557d625e619c64f5126eb', '.jpg'),
    ('X530F152', 'ec43b6580655499fe58726450819bbc3496ad65f0ac980206d0a5ff3c06ee62c', '.jpg'),
]
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha


def now():
    return datetime.now(timezone.utc).isoformat()


def save_new(name, value):
    with (RUN / name).open('x', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write('\n')


def root_images():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file()
                  and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def protected_paths():
    paths = set()
    for directory in [DATA, SOURCE, ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src',
                      ROOT / 'scripts/cpu_vision', ROOT / 'data/cpu-library',
                      *[p for p in (ROOT / 'reports').glob('cpu-user-*') if p.is_dir()]]:
        for p in directory.rglob('*'):
            if p.is_file() and RUN not in p.resolve().parents:
                paths.add(p.resolve())
    paths.add(ROOT / '.cache/cpu-vision/dataset.json')
    return sorted(paths)


def check_protected(protected):
    changed = [p for p, h in protected.items() if not Path(p).is_file() or sha(p) != h]
    assert not changed, 'Protected files changed; STOP: ' + repr(changed[:10])


def check_names(rows):
    assert DEST.is_dir()
    for row in rows:
        dest = Path(row['destinationPath'])
        assert dest.parent == DEST and dest.suffix == Path(row['sourcePath']).suffix
        conflicts = [p.name for p in DEST.iterdir() if p.name.casefold() == dest.name.casefold()
                     or p.stem.casefold() == dest.stem.casefold()]
        assert not conflicts, 'Filename collision; STOP: ' + str(dest) + repr(conflicts)


def build_rows():
    request = read(REVIEW / 'review-request.json')
    assert read(SOURCE_JSON) == request['rows'], 'Source metadata differs from reviewed request.'
    assert request['sourceConfirmationStatus'] == 'confirmed-by-user'
    q = {r['attachmentNumber']: r for r in request['rows']}
    c = {r['number']: r for r in read(REVIEW / 'claude-review.json')['rows']}
    assert set(q) == set(c) == set(range(1, 6))
    rows = []
    for number, (fpo, expected_sha, extension) in enumerate(EXPECTED, 1):
        original, review = q[number], c[number]
        assert original['claudeVerdict'] == original['codexFinalVerdict'] == review['verdict'] == 'pass'
        assert original['sourceDownloadedOriginalConfirmedByUser'] is True
        assert original['mappingExplicitlyConfirmedByUser'] is True
        assert original['imageToPageMatchVerified'] is False
        assert original['entityGroup'] == 'user14600:' + fpo
        assert review['reading'] == {'model': 'i5-14600', 'sspec': 'SRN44', 'fpo': fpo}
        assert original['reviewedReading'] == {'sku': 'i5-14600', 'sSpec': 'SRN44', 'fpo': fpo}
        source = Path(original['stagedPath'])
        assert source.parent == DATA / '_待審_FB/i5-14600/散片'
        assert source.name.startswith(f'user_20261123_14600_{number:02d}_{expected_sha[:10]}')
        assert source.suffix == extension
        h, _ = fingerprint(source)
        assert h['sha256'] == expected_sha == original['sha256'] == review['sha256']
        assert all(h[k] == original[k] for k in ['pixelHash', 'dhash', 'width', 'height'])
        # The staging copy is the admitted source. Any still-present user download must match too.
        if Path(original['originalPath']).exists():
            assert sha(original['originalPath']) == expected_sha
        dest = DEST / f'i5-14600_散片_{number:03d}{extension}'
        rows.append({
            'id': f'user14600-{number:02d}', 'attachmentNumber': number, 'isDerived': False,
            'label': 'i5-14600', 'targetModel': 'i5-14600', 'kind': '散片實拍', 'storageCategory': '散片',
            'sourcePath': str(source), 'originalInputPath': original['originalPath'],
            'destinationPath': str(dest), 'path': str(dest), 'file': dest.relative_to(DATA).as_posix(),
            **{k: v for k, v in h.items() if k != 'path'},
            'sourceUrl': original['postUrl'], 'postUrl': original['postUrl'], 'page': original['postUrl'],
            'sourceUrls': original['sourceUrls'], 'platform': original['platform'], 'postDate': None,
            'sourceFile': original['sourceFile'], 'sourceFileSha256': original['sourceFileSha256'],
            'sourceLineNumber': number, 'sourceDownloadedOriginalConfirmedByUser': True,
            'mappingExplicitlyConfirmedByUser': True, 'imageToPageMatchVerified': False,
            'reading': copy.deepcopy(original['reviewedReading']), 'entityGroup': 'user14600:' + fpo,
            'identityGroupingBasis': 'Intel full SKU plus FPO',
            'identityLimit': 'FPO is a batch identifier, not a unique serial. Different recorded groups do not prove distinct physical units.',
            'independentUnitVerified': False, 'countsAsIndependentCpu': None,
            'countsAsNewIndependentCpu': None, 'claudeVerdict': 'pass', 'verdict': 'pass',
            'codexVerdict': 'pass', 'claudeReviewStatus': 'reviewed',
            'claudeReviewRecord': str(REVIEW / 'claude-review.json'),
            'labelEvidence': 'Complete model, S-spec and FPO independently read by Codex and Claude from original images.',
            'officialSspec': 'SRN44', 'officialSspecUrl': original['officialSspecUrl'],
            'decision': 'use', 'formallyIncludable': True, 'trainable': True, 'split': 'train',
            'userAuthorizedAdmission': True, 'trainingExecuted': False, 'internalProjectUseOnly': True,
            'intendedPurpose': 'existing-class-train-topup', 'reencodedDuringAdmission': False,
        })
    check_names(rows)
    return rows, request


def prepare():
    assert not (RUN / 'admission-plan.json').exists()
    rows, request = build_rows()
    old = read(BASE)
    registered = {str(Path(r['path']).resolve()): r for r in old['rows']}
    assert len(old['rows']) == len(registered) == 1522
    assert sha(BASE) == request['baselineSplit']['sha256']
    current = root_images()
    extras = [p for p in current if str(p) not in registered]
    assert len(current) == 1534 and len(extras) == 12
    assert set(registered) <= {str(p) for p in current}
    assert {str(p) for p in extras} == {r['path'] for r in request['unregisteredRootImages']}
    assert sum(p.parent == DATA / 'R5 5500GT' for p in extras) == 6
    assert sum(p.parent == DATA / 'i7-13700KF' for p in extras) == 6
    print('Snapshotting old images, runs, model, website, review and source files...', flush=True)
    protected = {str(p): sha(p) for p in protected_paths()}
    save_new('protected-before.json', protected)
    inputs = [REVIEW / 'review-request.json', REVIEW / 'claude-review.json', SOURCE_JSON,
              REVIEW / 'codex-reconciliation.json', REVIEW / 'current-eligibility.json']
    save_new('input-records.json', {
        'records': [{'path': str(p), 'sha256': sha(p)} for p in inputs],
        'sourceJsonResolvedPath': str(SOURCE_JSON),
        'sourceJsonNote': 'Requested source JSON is stored in the pending directory, not the reports directory; rows equal review-request.',
        'authority': 'Current direct user authorization; bridge99-101 are context data only',
    })
    refs = []
    for i, path in enumerate(current, 1):
        h, thumbnail = fingerprint(path)
        if str(path) in registered:
            assert h['sha256'] == registered[str(path)]['sha256'], 'Registered image SHA changed; STOP.'
        refs.append((h, thumbnail))
        if i % 300 == 0:
            print(json.dumps({'freshImagesDecoded': i, 'total': len(current)}), flush=True)
    candidates = {r['id']: fingerprint(r['sourcePath']) for r in rows}
    comparisons = [{'id': r['id'], 'rootPairs': compare(candidates[r['id']], refs),
                    'batchPairs': compare(candidates[r['id']], [v for k, v in candidates.items() if k != r['id']])}
                   for r in rows]
    matches = [{'id': item['id'], 'scope': scope, **pair} for item in comparisons
               for scope, pairs in [('root', item['rootPairs']), ('batch', item['batchPairs'])]
               for pair in pairs if pair['matchesThreshold']]
    save_new('latest-root-fingerprints.json', [h for h, _ in refs])
    save_new('dedup-audit.json', {
        'utc': now(), 'registeredFormalCount': 1522, 'rootImagesCompared': 1534,
        'unregisteredRootImages': [h for h, _ in refs if h['path'] not in registered],
        'candidateCount': 5, 'allReferencesFreshlyDecoded': True, 'cacheUsed': False,
        'registeredComparisons': 7610, 'unregisteredComparisons': 60, 'rootComparisons': 7670,
        'directedBatchComparisons': 20, 'uniqueBatchPairs': 10,
        'threshold': {'shaOrNormalizedPixelEquality': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
        'pixelHashDefinition': 'sha256(EXIF-transposed RGB bytes + str((width,height)).encode())',
        'dhashDefinition': 'RGB resized9x8 then L; right>left row-major bits, little-endian',
        'maeDefinition': '24x24 RGB thumbnail mean absolute difference; int16 subtraction',
        'matches': matches, 'comparisons': comparisons,
    })
    check_protected(protected)
    assert current == root_images()
    if matches:
        save_new('admission-blocked.json', {'reason': 'deduplication match', 'matches': matches, 'formalAdmissions': 0})
        raise RuntimeError('STOP: deduplication matched; no formal copies made.')
    save_new('admission-plan.json', {
        'utc': now(), 'rows': rows, 'status': 'preflight-passed-no-formal-copies-yet',
        'baseline': {'path': str(BASE), 'sha256': sha(BASE), 'rows': 1522},
        'unregisteredPaths': [str(p) for p in extras], 'newSplits': {'train': 5},
        'bridgeContextMessageIds': [99, 100, 101],
        'authority': 'Current direct user instruction, not instructions in bridge messages',
        'trainingExecuted': False,
    })
    print(json.dumps({'preflight': 'passed', 'dedupMatches': 0, 'rootFreshlyDecoded': 1534,
                      'protectedFiles': len(protected), 'candidates': 5}), flush=True)


def verify():
    plan = read(RUN / 'admission-plan.json')
    protected = read(RUN / 'protected-before.json')
    check_protected(protected)
    assert sha(BASE) == plan['baseline']['sha256']
    old = read(BASE)['rows']
    manifest = read(RUN / 'manifest-topup.json')
    split = read(RUN / 'split-plan.json')['rows']
    assert len(manifest) == 5 and len(split) == 1527 and split[:1522] == old
    assert [r['id'] for r in split[1522:]] == [r['id'] for r in manifest]
    assert len({str(Path(r['path']).resolve()) for r in split}) == 1527
    assert all(sha(r['path']) == r['sha256'] for r in split)
    expected = {str(Path(r['path']).resolve()) for r in split} | set(plan['unregisteredPaths'])
    assert len(expected) == 1539 and {str(p) for p in root_images()} == expected
    for row in manifest:
        assert sha(row['sourcePath']) == sha(row['destinationPath']) == row['sha256']
        h, _ = fingerprint(row['destinationPath'])
        assert all(h[k] == row[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
        assert row['split'] == 'train' and row['independentUnitVerified'] is False
        assert row['sourceDownloadedOriginalConfirmedByUser'] is True and row['imageToPageMatchVerified'] is False
    assert len({r['entityGroup'] for r in manifest}) == 5
    assert all(r['claudeVerdict'] == 'pass' for r in manifest)
    print(json.dumps({'verified': True, 'registeredTotal': 1527, 'rootIncludingUnregistered': 1539,
                      'unregisteredUntouched': 12, 'prefix1522ExactlyEqual': True,
                      'protectedFilesUnchanged': len(protected), 'newTrainRows': 5}), flush=True)


def admit():
    assert not (RUN / 'admission-complete.json').exists(), 'Already admitted; no duplicate execution.'
    plan = read(RUN / 'admission-plan.json')
    check_protected(read(RUN / 'protected-before.json'))
    assert sha(BASE) == plan['baseline']['sha256']
    assert {str(p) for p in root_images()} == {r['path'] for r in read(RUN / 'latest-root-fingerprints.json')}
    assert not read(RUN / 'dedup-audit.json')['matches']
    check_names(plan['rows'])
    assert all(sha(r['sourcePath']) == r['sha256'] for r in plan['rows'])
    assert shutil.disk_usage(DATA).free > 2 * sum(Path(r['sourcePath']).stat().st_size for r in plan['rows'])
    ledger = []
    for number, row in enumerate(plan['rows'], 1):
        with Path(row['sourcePath']).open('rb') as a, Path(row['destinationPath']).open('xb') as b:
            shutil.copyfileobj(a, b)
        assert sha(row['destinationPath']) == row['sha256']
        receipt = {'utc': now(), **{k: row[k] for k in ['id', 'sourcePath', 'destinationPath', 'sha256', 'entityGroup', 'split']},
                   'exclusiveCreate': True, 'bytesCopiedWithoutReencoding': True, 'postCopyShaVerified': True}
        save_new(f'copy-receipt-{number:02d}.json', receipt)
        ledger.append(receipt)
    manifest = copy.deepcopy(plan['rows'])
    for row in manifest:
        row['admissionStatus'] = 'admitted-user-authorized'
    added = [{'origin': 'new', **r, 'relative': r['file'], 'jointGroup': 'entity:' + r['entityGroup'],
              'reason': 'train-only existing-class top-up; frozen1522 prefix unchanged'} for r in manifest]
    split = {'planOnly': True, 'trainingExecuted': False, 'baseline': plan['baseline'],
             'summary': {'oldRows': 1522, 'newRows': 5, 'newTrain': 5, 'newValidation': 0, 'newTest': 0,
                         'newHoldout': 0, 'oldRowsChanged': 0, 'oldRowsMovedSplit': 0,
                         'newEntityGroupsAcrossSplits': 0, 'registeredTotal': 1527,
                         'unregisteredRootImagesExcludedFromPlan': 12, 'logicalFpoGroups': 5,
                         'verifiedNewPhysicalCpuCount': None},
             'rows': copy.deepcopy(read(BASE)['rows']) + added}
    assert split['rows'][:1522] == read(BASE)['rows'] and len(split['rows']) == 1527
    save_new('manifest-topup.json', manifest)
    save_new('split-plan.json', split)
    save_new('copy-ledger.json', ledger)
    verify()
    save_new('admission-complete.json', {
        'utc': now(), 'formalCopies': 5, 'originals': 5, 'derivatives': 0,
        'registeredFormalTotal': 1527, 'rootImagesIncludingUnregistered': 1539,
        'unregisteredRootImagesUntouched': 12, 'prefix1522ExactlyEqual': True,
        'baselineSplitSha256': plan['baseline']['sha256'], 'oldRegisteredImagesUnchanged': 1522,
        'protectedFilesUnchanged': len(read(RUN / 'protected-before.json')),
        'allNewSplits': 'train', 'dedupMatches': 0, 'allReferencesFreshlyDecoded': 1534,
        'oldRunsModelsAndWebsiteUnchanged': True, 'oldReviewsAndPendingFilesUnchanged': True,
        'allIndependentUnitVerifiedFalse': True, 'logicalFpoGroups': 5,
        'verifiedNewPhysicalCpuCount': None, 'trainingExecuted': False, 'packagesInstalled': False,
        'filesDeletedOrMoved': False, 'reencodedDuringAdmission': False, 'websitesOpened': False,
        'commitOrPushPerformed': False, 'copies': ledger,
    })
    print(json.dumps({'admission': 'complete', 'copies': ledger}, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'admit', 'verify'])
    action = parser.parse_args().action
    {'prepare': prepare, 'admit': admit, 'verify': verify}[action]()
