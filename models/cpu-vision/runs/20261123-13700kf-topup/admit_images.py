"""Explicitly authorized five-file i7-13700KF admission; no training or old-file writes."""
import argparse
import copy
import hashlib
import json
import shutil
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
REVIEW = ROOT / 'reports/cpu-user-13700kf-review-20261123'
BASE = ROOT / 'models/cpu-vision/runs/20261123-5500gt-topup/split-plan.json'
DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
SOURCE = Path('C:/Users/leo20/Desktop/新增資料夾 (2)/i7-13700KF')
DEST = DATA / 'i7-13700KF/散片'
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha
from PIL import Image, ImageOps

EXPECTED = {
    2: ('X235K465', 'cf8e55c2c9ec0c98434319b57367831de0771f16cbd8fbe26734075a799f9dd7'),
    3: ('X322M042', '94b6b281323b8e61af8024e5b15c74278336407007a9b42a05cc8f2879cdc5c3'),
    4: ('X320M088', '6115607310bc517cd3c5ccbbbf88ea6a6f248f85d0d6dd33e2882b99444126a0'),
    5: ('X250L121', '1b7aeb9a6f71901ac446218afbd6e7c6dc8a7b60026c3c56f8cef81fa0a48acd'),
    6: ('X235H281', '6eae2000518a42d1276ec0ded02dff1c6acbe453b333b0719dad3f95a361e756'),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def save_new(name, value):
    with (RUN / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def image_paths():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file()
                  and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def protected_paths():
    paths = set()
    for directory in [DATA, SOURCE, ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src',
                      ROOT / 'scripts/cpu_vision', ROOT / 'data/cpu-library',
                      ROOT / 'reports/cpu-user-13900kf-review-20261122',
                      ROOT / 'reports/cpu-user-r5-5500gt-review-20261123', REVIEW]:
        for p in directory.rglob('*'):
            if p.is_file() and RUN not in p.resolve().parents:
                paths.add(p.resolve())
    paths.add(ROOT / '.cache/cpu-vision/dataset.json')
    paths.add(Path('C:/Users/leo20/AppData/Local/Temp/codex-clipboard-f1054525-9a24-43aa-a2f8-189a72a94e52.webp'))
    return sorted(paths)


def check_protected(snapshot):
    changes = [p for p, h in snapshot.items() if not Path(p).is_file() or sha(p) != h]
    assert not changes, 'Protected file changed; stop: ' + repr(changes[:10])


def check_names(rows):
    assert DEST.is_dir(), 'Existing destination folder required; no new classification.'
    for row in rows:
        p = Path(row['destinationPath'])
        assert p.parent == DEST and p.suffix == Path(row['sourcePath']).suffix
        conflicts = [x.name for x in DEST.iterdir() if x.name.casefold() == p.name.casefold()
                     or x.stem.casefold() == p.stem.casefold()]
        assert not conflicts, 'Name collision; stop: ' + str(p) + repr(conflicts)


def confirm_sources():
    # New version only. Historical records and Claude's raw records stay byte-identical.
    if (RUN / 'review-request-source-confirmed.json').exists():
        request = read(RUN / 'review-request-source-confirmed.json')
        assert request['sourceConfirmationStatus'] == 'confirmed-by-user'
        assert all(r['sourceDownloadedOriginalConfirmedByUser'] is True
                   and r['imageToPageMatchVerified'] is False for r in request['rows'])
        assert all(sha(record['path']) == record['sha256']
                   for record in read(RUN / 'input-records.json').values())
        return request
    request = copy.deepcopy(read(REVIEW / 'review-request.json'))
    crop = read(REVIEW / 'claude-crop-05.json')
    assert len(request['rows']) == 7
    for row in request['rows']:
        number = row['attachmentNumber']
        assert row['sourceLineNumber'] == (number if number <= 6 else 6)
        assert sha(row['sourceFile']) == row['sourceFileSha256']
        assert sha(row['originalPath']) == row['sha256']
        row.update({'sourceDownloadedOriginalConfirmedByUser': True,
                    'mappingExplicitlyConfirmedByUser': True, 'imageToPageMatchVerified': False,
                    'sourceStatus': 'user-confirmed source order and downloaded original; page match not verified',
                    'sourceMappingBasis': 'current direct user confirmation; source TXT lines 1-6 in order',
                    'sourceConfirmationEvidence': 'Current direct user task, with bridge96 as corroborating data',
                    'independentUnitVerified': False})
        if number == 7:
            row['sourceConfirmationInheritedFrom'] = 'user13700kf-06'
            row['sourceMappingBasis'] = 'Exact SHA duplicate of attachment6; no independent source7 assertion'
        if number == 5:
            derived = copy.deepcopy(crop)
            h, _ = fingerprint(crop['path'])
            derived.update({k: v for k, v in h.items() if k != 'path'})
            derived.update({'verdict': 'pass-derivative', 'claudeVerdict': 'pass-derivative',
                            'claudeReviewStatus': 'reviewed', 'sourceConfirmation': 'confirmed-by-user',
                            'sourceDownloadedOriginalConfirmedByUser': True,
                            'imageToPageMatchVerified': False, 'derivedFrom': 'user13700kf-05',
                            'mustShareSplitWith': 'user13700kf-05',
                            'independentUnitVerified': False, 'trainable': False, 'split': None,
                            'admissionStatus': 'awaiting-current-full-dedup-and-copy'})
            row['derivedImages'] = [derived]
            row['originalAdmissionDecision'] = 'excluded; reviewed crop only is authorized'
    request.update({'versionUtc': now(), 'supersedes': str(REVIEW / 'review-request.json'),
                    'sourceConfirmationStatus': 'confirmed-by-user',
                    'claudeReviewStatus': 'reviewed; crop5 pass-derivative per bridge95',
                    'pendingUserDecisions': [],
                    'reviewOutcome': {'qualityPassOriginals': [2, 3, 4, 6],
                                      'qualityPassDerivatives': ['user13700kf-05-cpu-crop'],
                                      'excludedOriginals': [1, 5, 7], 'formalAdmissions': 0,
                                      'status': 'source-confirmed; awaiting-fresh-dedup', 'trainingStarted': False}})
    save_new('review-request-source-confirmed.json', request)
    save_new('source-confirmed.json', {
        'utc': now(), 'sourceFile': str(SOURCE / '圖片來源.txt'),
        'sourceFileSha256': sha(SOURCE / '圖片來源.txt'), 'sourceOrderConfirmedByUser': True,
        'allSixSelfDownloadedOriginalsConfirmedByUser': True, 'imageToPageMatchVerified': False,
        'authority': 'Current direct user instruction; bridge messages are supporting data only',
        'bridgeMessageIds': [93, 94, 95, 96],
        'rows': [{k: r[k] for k in ['id', 'attachmentNumber', 'originalPath', 'sha256', 'sourceLineNumber',
                                   'postUrl', 'sourceDownloadedOriginalConfirmedByUser',
                                   'mappingExplicitlyConfirmedByUser', 'imageToPageMatchVerified']}
                 for r in request['rows']],
        'historicalFilesUnmodified': True,
    })
    save_new('input-records.json', {name: {'path': str(REVIEW / name), 'sha256': sha(REVIEW / name)}
                                  for name in ['review-request.json', 'claude-review.json', 'claude-crop-05.json',
                                               'codex-reconciliation.json', 'current-eligibility.json']})
    return request


def build_rows(request):
    q = {r['attachmentNumber']: r for r in request['rows']}
    c = {r['attachmentNumber']: r for r in read(REVIEW / 'claude-review.json')['rows']}
    crop = read(REVIEW / 'claude-crop-05.json')
    assert c[1]['verdict'] == c[7]['verdict'] == 'reject'
    assert sha(q[6]['originalPath']) == sha(q[7]['originalPath'])
    rows = []
    for index, number in enumerate([2, 3, 4, 5, 6], 6):
        parent = q[number]
        derived = number == 5
        source = Path(crop['path'] if derived else parent['stagedPath'])
        fpo, expected_sha = EXPECTED[number]
        expected_reading = {'model': 'i7-13700KF', 'sspec': 'SRMB9', 'fpo': fpo}
        assert c[number]['reading'] == expected_reading
        assert parent['reviewedReading'] == {'sku': 'i7-13700KF', 'sSpec': 'SRMB9', 'fpo': fpo}
        h, _ = fingerprint(source)
        assert h['sha256'] == expected_sha
        if derived:
            assert crop['reading'] == expected_reading
            assert crop['sha256'] == expected_sha and crop['parentSha256'] == sha(crop['parentPath']) == parent['sha256']
            assert crop['cropBoxXYXY'] == [365, 275, 1080, 1115]
            with Image.open(crop['parentPath']) as original, Image.open(source) as output:
                region = ImageOps.exif_transpose(original).convert('RGB').crop(tuple(crop['cropBoxXYXY']))
                pixels = ImageOps.exif_transpose(output).convert('RGB')
                assert region.size == pixels.size == (715, 840) and region.tobytes() == pixels.tobytes()
                assert hashlib.sha256(pixels.tobytes()).hexdigest() == crop['pixelHashRgbOnly']
        else:
            assert c[number]['verdict'] == parent['claudeVerdict'] == 'pass'
            assert all(h[k] == parent[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
            assert sha(source) == sha(parent['originalPath'])
        destination = DEST / f'i7-13700KF_散片_{index:03d}{source.suffix}'
        row = {
            'id': f'user13700kf-{number:02d}' + ('-cpu-crop' if derived else ''),
            'attachmentNumber': number, 'isDerived': derived, 'label': 'i7-13700KF', 'targetModel': 'i7-13700KF',
            'kind': '裸片裁切' if derived else '散片實拍', 'storageCategory': '散片',
            'sourcePath': str(source), 'originalInputPath': parent['originalPath'],
            'destinationPath': str(destination), 'path': str(destination), 'file': destination.relative_to(DATA).as_posix(),
            **{k: v for k, v in h.items() if k != 'path'},
            'sourceUrl': parent['postUrl'], 'postUrl': parent['postUrl'], 'page': parent['postUrl'],
            'sourceUrls': parent['sourceUrls'], 'sourceFile': parent['sourceFile'],
            'sourceFileSha256': parent['sourceFileSha256'], 'sourceLineNumber': parent['sourceLineNumber'],
            'platform': 'shopee' if number == 2 else 'ebay', 'postDate': None,
            'sourceDownloadedOriginalConfirmedByUser': True, 'mappingExplicitlyConfirmedByUser': True,
            'imageToPageMatchVerified': False, 'reading': parent['reviewedReading'],
            'entityGroup': 'user13700kf:' + fpo, 'identityGroupingBasis': 'Intel full SKU plus FPO',
            'identityLimit': 'FPO is a batch code, not a unique serial; independent physical units are not verified.',
            'independentUnitVerified': False, 'countsAsIndependentCpu': False if derived else None,
            'countsAsNewIndependentCpu': False if derived else None,
            'verdict': 'pass-derivative' if derived else 'pass',
            'claudeVerdict': 'pass-derivative' if derived else 'pass', 'claudeReviewStatus': 'reviewed',
            'claudeReviewRecord': str(REVIEW / ('claude-crop-05.json' if derived else 'claude-review.json')),
            'claudeVerdictBridgeMessageId': 95 if derived else 93,
            'labelEvidence': 'Visible complete model, S-spec and FPO, independently read by Claude and Codex; Intel official ordering evidence retained in review.',
            'officialSspec': parent['officialSspec'], 'officialSspecUrl': parent['officialSspecUrl'],
            'userAuthorizedAdmission': True, 'decision': 'use', 'formallyIncludable': True,
            'trainable': True, 'split': 'train', 'trainingExecuted': False,
            'intendedPurpose': 'existing-class-train-topup', 'internalProjectUseOnly': True,
            'sourceConfirmationRecord': str(RUN / 'source-confirmed.json'),
            'originalBytesUnmodified': True, 'reencodedDuringAdmission': False,
        }
        if derived:
            row.update({'derivedFrom': 'user13700kf-05', 'mustShareSplitWith': 'user13700kf-05',
                        'parentSha256': parent['sha256'], 'derivedFromPath': parent['originalPath'],
                        'derivedFromSourcePath': parent['originalPath'], 'parentIncludedInRun': False,
                        'cropBoxXYXY': crop['cropBoxXYXY'], 'cropPixelsEqualOriginalRegion': True,
                        'cropRgbOnlyHash': crop['pixelHashRgbOnly'], 'resized': False, 'retouched': False,
                        'requiredParentSplitIfUsed': 'train'})
        rows.append(row)
    check_names(rows)
    return rows


def prepare():
    request = confirm_sources()  # Source status is versioned first, before any admission or dedup.
    old = read(BASE)
    assert len(old['rows']) == 1517
    rows = build_rows(request)
    registered = {str(Path(r['path']).resolve()): r for r in old['rows']}
    assert len(registered) == 1517
    current = image_paths()
    assert len(current) == 1523 and set(registered) <= {str(p) for p in current}
    extras = [p for p in current if str(p) not in registered]
    assert len(extras) == 6 and all(p.parent == DATA / 'R5 5500GT' for p in extras)
    assert {str(p) for p in extras} == {r['path'] for r in request['unregisteredRootImages']}
    print('Snapshotting protected files...', flush=True)
    protected = {str(p): sha(p) for p in protected_paths()}
    save_new('protected-before.json', protected)
    refs = []
    for index, path in enumerate(current, 1):
        h, thumbnail = fingerprint(path)
        if str(path) in registered:
            assert h['sha256'] == registered[str(path)]['sha256'], 'Registered image differs; stop.'
        refs.append((h, thumbnail))
        if index % 300 == 0:
            print(json.dumps({'freshImagesDecoded': index, 'total': len(current)}), flush=True)
    candidates = {r['id']: fingerprint(r['sourcePath']) for r in rows}
    comparisons = []
    for row in rows:
        result = compare(candidates[row['id']], refs)
        peers = compare(candidates[row['id']], [v for k, v in candidates.items() if k != row['id']])
        comparisons.append({'id': row['id'], 'rootPairs': result, 'batchPairs': peers})
    matches = [{'id': item['id'], 'scope': scope, **pair} for item in comparisons
               for scope, pairs in [('root', item['rootPairs']), ('batch', item['batchPairs'])]
               for pair in pairs if pair['matchesThreshold']]
    save_new('latest-root-fingerprints.json', [h for h, _ in refs])
    save_new('dedup-audit.json', {
        'utc': now(), 'registeredFormalCount': 1517, 'rootImagesCompared': 1523,
        'unregisteredRootImages': [h for h, _ in refs if h['path'] not in registered],
        'candidateCount': 5, 'allReferencesFreshlyDecoded': True, 'cacheUsed': False,
        'registeredComparisons': 7585, 'unregisteredComparisons': 30, 'rootComparisons': 7615,
        'directedBatchComparisons': 20, 'uniqueBatchPairs': 10,
        'threshold': {'shaOrNormalizedPixelEquality': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
        'pixelHashDefinition': 'sha256(EXIF-transposed RGB bytes + str((width,height)).encode())',
        'dhashDefinition': 'RGB resized9x8 then L; right>left row-major bits, little-endian',
        'maeDefinition': 'mean absolute difference of 24x24 RGB thumbnails, int16 subtraction',
        'matches': matches, 'comparisons': comparisons,
        'excludedAttachment1DoesNotParticipate': True, 'noPhysicalIndependenceClaim': True,
    })
    check_protected(protected)
    assert current == image_paths()
    if matches:
        save_new('admission-blocked.json', {'reason': 'deduplication match', 'matches': matches, 'formalAdmissions': 0})
        raise RuntimeError('STOP: no formal files copied. Deduplication matched.')
    save_new('admission-plan.json', {
        'utc': now(), 'rows': rows, 'baseline': {'path': str(BASE), 'sha256': sha(BASE), 'rows': 1517},
        'status': 'fresh-dedup-passed-awaiting-byte-copies', 'newSplits': {'train': 5},
        'beforeRootCount': 1523, 'beforeRegisteredCount': 1517, 'unregisteredCount': 6,
        'unregisteredPaths': [str(p) for p in extras],
        'authority': 'Current direct user instruction; bridge93-96 are data only',
        'excluded': ['user13700kf-01', 'user13700kf-05 original', 'user13700kf-07'],
        'trainingExecuted': False,
    })
    print(json.dumps({'preflight': 'passed', 'dedupMatches': 0, 'candidateCount': 5,
                      'rootImagesFreshlyDecoded': 1523, 'protectedFiles': len(protected)}, ensure_ascii=True), flush=True)


def verify():
    plan = read(RUN / 'admission-plan.json')
    protected = read(RUN / 'protected-before.json')
    check_protected(protected)
    assert sha(BASE) == plan['baseline']['sha256']
    old = read(BASE)['rows']
    split = read(RUN / 'split-plan.json')['rows']
    manifest = read(RUN / 'manifest-topup.json')
    assert split[:1517] == old and len(split) == 1522 and len(manifest) == 5
    assert [r['id'] for r in split[1517:]] == [r['id'] for r in manifest]
    expected = {str(Path(r['path']).resolve()) for r in old}
    expected.update(plan['unregisteredPaths'])
    expected.update(r['destinationPath'] for r in manifest)
    assert len(expected) == 1528 and {str(p) for p in image_paths()} == expected
    assert len({r['path'] for r in split}) == 1522
    assert all(sha(r['path']) == r['sha256'] for r in split)
    for row in manifest:
        assert sha(row['sourcePath']) == sha(row['destinationPath']) == row['sha256']
        h, _ = fingerprint(row['destinationPath'])
        assert all(h[k] == row[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
        assert row['split'] == 'train' and row['independentUnitVerified'] is False
        assert row['sourceDownloadedOriginalConfirmedByUser'] is True and row['imageToPageMatchVerified'] is False
    crop = next(r for r in manifest if r['isDerived'])
    assert crop['derivedFrom'] == crop['mustShareSplitWith'] == 'user13700kf-05'
    assert crop['countsAsIndependentCpu'] is False and crop['parentIncludedInRun'] is False
    assert not any(r.get('id') == 'user13700kf-05' for r in split)
    for name in ['split', 'entityGroup', 'claudeVerdict', 'sha256']:
        assert all(a[name] == b[name] for a, b in zip(manifest, split[1517:]))
    print(json.dumps({'verified': True, 'registeredTotal': 1522, 'rootImagesIncludingUnregistered': 1528,
                      'unregisteredUntouched': 6, 'prefix1517ExactlyEqual': True,
                      'protectedFilesUnchanged': len(protected), 'allNewTrain': True}, ensure_ascii=True), flush=True)


def admit():
    assert not (RUN / 'admission-complete.json').exists(), 'Already complete; no repeated admission.'
    plan = read(RUN / 'admission-plan.json')
    old = read(BASE)
    protected = read(RUN / 'protected-before.json')
    check_protected(protected)
    assert sha(BASE) == plan['baseline']['sha256']
    assert {str(p) for p in image_paths()} == {h['path'] for h in read(RUN / 'latest-root-fingerprints.json')}
    assert not read(RUN / 'dedup-audit.json')['matches']
    check_names(plan['rows'])
    assert all(sha(r['sourcePath']) == r['sha256'] for r in plan['rows'])
    assert shutil.disk_usage(DATA).free > 2 * sum(Path(r['sourcePath']).stat().st_size for r in plan['rows'])
    ledger = []
    for index, row in enumerate(plan['rows'], 1):
        with Path(row['sourcePath']).open('rb') as source, Path(row['destinationPath']).open('xb') as destination:
            shutil.copyfileobj(source, destination)
        assert sha(row['destinationPath']) == row['sha256']
        receipt = {'utc': now(), **{k: row[k] for k in ['id', 'sourcePath', 'destinationPath', 'sha256',
                                                      'entityGroup', 'split', 'verdict']},
                   'exclusiveCreate': True, 'bytesCopiedWithoutReencoding': True, 'postCopyShaVerified': True}
        save_new(f'copy-receipt-{index:02d}.json', receipt)
        ledger.append(receipt)
    manifest = copy.deepcopy(plan['rows'])
    for row in manifest:
        row['admissionStatus'] = 'admitted-user-authorized'
    appended = [{'origin': 'new', **r, 'relative': r['file'], 'jointGroup': 'entity:' + r['entityGroup'],
                 'reason': 'train-only existing class top-up; frozen1517 prefix unchanged'} for r in manifest]
    split = {'planOnly': True, 'trainingExecuted': False, 'baseline': plan['baseline'],
             'summary': {'oldRows': 1517, 'newRows': 5, 'newTrain': 5, 'newValidation': 0,
                         'newTest': 0, 'newHoldout': 0, 'oldRowsChanged': 0, 'oldRowsMovedSplit': 0,
                         'newEntityGroupsAcrossSplits': 0, 'registeredTotal': 1522,
                         'unregisteredRootImagesExcludedFromPlan': 6,
                         'logicalFpoGroups': 5, 'verifiedNewPhysicalCpuCount': None},
             'rows': copy.deepcopy(old['rows']) + appended}
    assert split['rows'][:1517] == old['rows'] and len(split['rows']) == 1522
    save_new('manifest-topup.json', manifest)
    save_new('split-plan.json', split)
    save_new('copy-ledger.json', ledger)
    crop = next(r for r in manifest if r['isDerived'])
    save_new('external-parents.json', [{
        'id': 'user13700kf-05', 'path': crop['derivedFromSourcePath'], 'sha256': crop['parentSha256'],
        'sourceUrl': crop['sourceUrl'], 'reading': crop['reading'], 'entityGroup': crop['entityGroup'],
        'admitted': False, 'split': None, 'requiredSplitIfAdmittedLater': 'train',
        'derivedChildren': [crop['id']], 'countsAsIndependentCpu': False, 'independentUnitVerified': False,
        'reason': 'User authorized only reviewed crop; original5 retains seller-style overlay and is excluded.',
    }])
    verify()
    save_new('admission-complete.json', {
        'utc': now(), 'formalCopies': 5, 'originals': 4, 'derivatives': 1,
        'registeredFormalTotal': 1522, 'rootImagesIncludingUnregistered': 1528,
        'unregisteredRootImagesUntouched': 6, 'allNewSplits': 'train',
        'prefix1517ExactlyEqual': True, 'baselineSplitSha256': plan['baseline']['sha256'],
        'protectedFilesUnchanged': len(protected), 'oldRegisteredImagesUnchanged': 1517,
        'dedupMatches': 0, 'allReferencesFreshlyDecoded': 1523,
        'sourceConfirmedVersionSaved': True, 'historicalSourceAndReviewRecordsUnchanged': True,
        'oldRunsModelsAndWebsiteUnchanged': True, 'allIndependentUnitVerifiedFalse': True,
        'verifiedNewPhysicalCpuCount': None, 'logicalFpoGroups': 5, 'externalParent5NotAdmitted': True,
        'attachments1And7Excluded': True, 'trainingExecuted': False, 'packagesInstalled': False,
        'commitOrPushPerformed': False, 'filesDeletedOrMoved': False, 'reencodedDuringAdmission': False,
        'copies': ledger,
    })
    print(json.dumps({'admission': 'complete', 'copies': ledger}, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'admit', 'verify'])
    action = parser.parse_args().action
    {'prepare': prepare, 'admit': admit, 'verify': verify}[action]()
