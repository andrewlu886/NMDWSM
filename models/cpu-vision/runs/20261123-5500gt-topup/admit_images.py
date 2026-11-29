"""User-authorized seven-image AMD top-up; prepare/dedup before exclusive byte copies."""
import argparse
import copy
import json
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
REVIEW = ROOT / 'reports/cpu-user-r5-5500gt-review-20261123'
sys.path.insert(0, str(ROOT / 'reports/cpu-user-13900kf-review-20261122'))
from review_fingerprints import compare, fingerprint, read, sha
from PIL import Image, ImageOps

DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
MODEL = 'R5-5500GT'
MODEL_DIR = DATA / MODEL
BASE = ROOT / 'models/cpu-vision/runs/20261123-13900kf-topup/split-plan.json'
EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}


def now():
    return datetime.now(timezone.utc).isoformat()


def save_new(name, data):
    with (RUN / name).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def formal_paths():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file() and p.suffix.lower() in EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def protected_paths():
    paths = set(formal_paths())
    for root in [ROOT / 'models/cpu-vision', ROOT / 'public', ROOT / 'src', ROOT / 'scripts/cpu_vision',
                 ROOT / 'data/cpu-library', ROOT / 'reports/cpu-user-13900kf-review-20261122', REVIEW,
                 DATA / '_待審_FB', Path('C:/Users/leo20/Desktop/新增資料夾 (2)/R5 5500GT')]:
        for path in root.rglob('*'):
            if path.is_file() and RUN not in path.resolve().parents:
                paths.add(path.resolve())
    paths.add((ROOT / '.cache/cpu-vision/dataset.json').resolve())
    paths.add(Path(read(RUN / 'supplemental-source-07.json')['originalInputPath']).resolve())
    return sorted(paths)


def check_protected(protected):
    changed = [p for p, expected in protected.items() if not Path(p).is_file() or sha(p) != expected]
    assert not changed, 'Protected inputs changed; stop: ' + repr(changed[:10])


def check_names(rows):
    for row in rows:
        path = Path(row['destinationPath'])
        assert path.parent.is_dir() and MODEL_DIR.resolve() in path.resolve().parents
        conflicts = [p.name for p in path.parent.iterdir() if p.name.casefold() == path.name.casefold()
                     or p.stem.casefold() == path.stem.casefold()]
        assert not conflicts, 'Filename conflict; stop: ' + str(path) + repr(conflicts)


def build_rows():
    q = {r['attachmentNumber']: r for r in read(REVIEW / 'review-request.json')['rows']}
    c = {r['attachmentNumber']: r for r in read(REVIEW / 'claude-review.json')['rows']}
    assert read(REVIEW / 'claude-serial-crops-check.json')['result'] == 'pass'
    additional = read(REVIEW / 'additional-2402sus-32eec3e0e7-claude-review.json')
    supplement = read(RUN / 'supplemental-source-07.json')
    assert additional['overallVerdict'] == 'pass' and additional['agreesWithCodexInitialRead']
    assert additional['source']['userConfirmedSelfDownloadedOriginal']
    assert additional['source']['url'] == supplement['sourceUrl']
    assert supplement['sourceUrl'] == 'https://home.gamer.com.tw/artwork.php?sn=5956251'
    assert supplement['sha256'] == '32eec3e0e7d23941dbd22323ca0b2396d74ce27c8780f673dd53fa9f530620bb'
    serials = {1: '9ABL720X30058', 2: '9AMM271R50312', 3: '9ACF317M40258',
               4: '9ABM246X30013', 7: '9ACH809M40291'}
    selection = [(1, False, '散片', 2), (4, True, '散片', 3), (7, False, '散片', 4),
                 (2, False, '盒裝', 11), (2, True, '盒裝', 12),
                 (3, False, '盒裝', 13), (3, True, '盒裝', 14)]
    rows = []
    for number, cropped, category, index in selection:
        derivative = None
        if number == 7:
            source = Path(supplement['stagedPath'])
            expected = supplement
            reading = supplement['reading']
            assert all(additional['readings'][k]['text'] == reading[k] for k in ['opn', 'fpo', 'serial'])
            post_url, source_urls = supplement['sourceUrl'], [supplement['sourceUrl']]
            review_record = REVIEW / 'additional-2402sus-32eec3e0e7-claude-review.json'
            parent_path = None
            original_record = supplement
        else:
            original_record = q[number]
            reading = c[number]['claudeReading']
            assert c[number]['claudeVerdict'] == q[number]['claudeVerdict'] == 'pass'
            assert q[number]['reviewedSerial'] == reading['serial']
            post_url, source_urls = q[number]['postUrl'], q[number]['sourceUrls']
            review_record = REVIEW / 'claude-review.json'
            parent_path = q[number]['stagedPath'] or q[number]['originalPath']
            assert q[number]['sourceDownloadedOriginalConfirmedByUser']
            if cropped:
                record = read(REVIEW / f'claude-crop-{number:02d}.json')
                derivative = next(d for d in q[number]['derivedImages'] if d['sha256'] == record['sha256'])
                assert derivative['claudeVerdict'] == 'pass-derivative'
                assert derivative['entityGroup'] == 'user5500gt:' + serials[number]
                expected = derivative
                source = Path(record['path'])
                assert record['parentSha256'] == q[number]['sha256'] == sha(record['parentPath'])
                with Image.open(record['parentPath']) as parent, Image.open(source) as crop:
                    region = ImageOps.exif_transpose(parent).convert('RGB').crop(tuple(record['cropBoxXYXY']))
                    pixels = ImageOps.exif_transpose(crop).convert('RGB')
                    assert region.size == pixels.size and region.tobytes() == pixels.tobytes()
                review_record = REVIEW / f'claude-crop-{number:02d}.json'
            else:
                expected = q[number]
                source = Path(q[number]['stagedPath'])
        h, _ = fingerprint(source)
        assert h['sha256'] == expected['sha256']
        for key in ['pixelHash', 'dhash', 'width', 'height']:
            if key in expected:
                assert h[key] == expected[key]
        assert reading['sku'] == MODEL and reading['opn'] == '100-000001489' and reading['serial'] == serials[number]
        destination = MODEL_DIR / category / f'{MODEL}_{category}_{index:03d}{source.suffix}'
        row = {
            'id': f'user5500gt-{number:02d}' + ('-cpu-crop' if cropped else ''),
            'attachmentNumber': number, 'isDerived': cropped, 'label': MODEL, 'targetModel': MODEL,
            'kind': ('裸片裁切' if number == 4 else '盒裝開窗裁切') if cropped else
                    '完整裸片實拍' if category == '散片' else '盒裝開窗',
            'storageCategory': category, 'sourcePath': str(source), 'destinationPath': str(destination),
            'path': str(destination), 'file': destination.relative_to(DATA).as_posix(),
            **{k: v for k, v in h.items() if k != 'path'},
            'sourceUrl': post_url, 'postUrl': post_url, 'page': post_url, 'sourceUrls': source_urls,
            'platform': 'bahamut' if number == 7 else 'ebay' if 'ebay.com' in post_url else 'ptt',
            'postDate': original_record.get('postDate'), 'sourceDownloadedOriginalConfirmedByUser': True,
            'imageToPageMatchVerified': False, 'reading': copy.deepcopy(reading),
            'entityGroup': 'user5500gt:' + serials[number], 'identityGroupingBasis': 'SKU+complete-AMD-serial',
            'verdict': 'pass-derivative' if cropped else 'pass',
            'claudeVerdict': 'pass-derivative' if cropped else 'pass', 'claudeReviewStatus': 'reviewed',
            'claudeReviewRecord': str(review_record),
            'decision': 'use', 'trainable': True, 'split': 'train', 'formallyIncludable': True,
            'independentUnitVerified': False, 'countsAsIndependentCpu': False if cropped else None,
            'countsAsNewIndependentCpu': False if cropped else None,
            'intendedPurpose': 'existing-class-train-topup', 'userAuthorizedAdmission': True,
            'trainingExecuted': False, 'internalProjectUseOnly': True,
            'labelEvidence': 'Visible model/OPN and full serial, independently reviewed by Codex and Claude; not derived from filename.',
        }
        if number == 7:
            row['unmappedUserProvidedUrls'] = supplement['unmappedUserProvidedUrls']
            row['originalInputPath'] = supplement['originalInputPath']
            row['historicalIdentityCaveat'] = {'relative': 'R5-5500GT/盒裝/R5-5500GT_盒裝_010.jpg',
                                             'sharedBatchCode': '2402SUS',
                                             'historicalSerialTentative': '9ACH446M40012',
                                             'historicalSerialVerified': False,
                                             'merged': False, 'verifiedDistinctPhysicalCpu': False}
        if cropped:
            row.update({'derivedFrom': f'user5500gt-{number:02d}', 'derivedFromSourcePath': parent_path,
                        'derivedFromPath': parent_path, 'parentSha256': original_record['sha256'],
                        'cropBoxXYXY': derivative['cropBoxXYXY'], 'cropPixelsEqualOriginalRegion': True,
                        'mustShareSplitWith': f'user5500gt-{number:02d}',
                        'requiredParentSplitIfUsed': 'train', 'parentIncludedInRun': number != 4,
                        'resized': False, 'retouched': False})
        rows.append(row)
    by_id = {r['id']: r for r in rows}
    for row in rows:
        if row['isDerived'] and row['parentIncludedInRun']:
            parent = by_id[row['derivedFrom']]
            row['derivedFromPath'] = parent['destinationPath']
            assert parent['entityGroup'] == row['entityGroup'] and parent['split'] == row['split']
    check_names(rows)
    return rows


def prepare():
    assert not (RUN / 'admission-plan.json').exists(), 'Preflight exists; do not overwrite.'
    old = read(BASE)
    current = formal_paths()
    assert len(old['rows']) == len(current) == 1510
    by_path = {str(Path(r['path']).resolve()): r for r in old['rows']}
    assert len(by_path) == 1510 and set(by_path) == {str(p) for p in current}
    rows = build_rows()
    print('Snapshotting protected files...', flush=True)
    protected = {str(path): sha(path) for path in protected_paths()}
    save_new('protected-before.json', protected)
    baseline = []
    for i, path in enumerate(current):
        h, thumbnail = fingerprint(path)
        assert h['sha256'] == by_path[str(path)]['sha256'], 'Old file SHA differs; stop.'
        baseline.append((h, thumbnail))
        if (i + 1) % 300 == 0:
            print(json.dumps({'freshFormalImagesDecoded': i + 1, 'total': len(current)}), flush=True)
    candidates = {r['id']: fingerprint(r['sourcePath']) for r in rows}
    comparisons = []
    # The supplemental image is audited first. Every candidate is checked against all six peers.
    order = sorted(rows, key=lambda r: r['attachmentNumber'] != 7)
    for row in order:
        candidate = candidates[row['id']]
        comparisons.append({'id': row['id'], 'formalPairs': compare(candidate, baseline),
                            'batchPairs': compare(candidate, [v for key, v in candidates.items() if key != row['id']])})
    matches = [{'id': a['id'], 'scope': scope, **p} for a in comparisons
               for scope, pairs in [('formal', a['formalPairs']), ('batch', a['batchPairs'])]
               for p in pairs if p['matchesThreshold']]
    save_new('latest-formal-fingerprints.json', [r[0] for r in baseline])
    save_new('dedup-audit.json', {
        'utc': now(), 'formalCount': 1510, 'candidateCount': 7, 'allFormalImagesFreshlyDecoded': True,
        'cacheUsed': False, 'threshold': {'exactShaOrPixelHash': True, 'dhashMax': 8, 'mae24RgbStrictlyLessThan': 18},
        'formalComparisons': 10570, 'directedBatchComparisons': 42, 'uniqueBatchPairs': 21,
        'matches': matches, 'comparisons': comparisons,
    })
    check_protected(protected)
    assert current == formal_paths()
    if matches:
        save_new('admission-blocked.json', {'reason': 'deduplication match', 'matches': matches, 'formalAdmissions': 0})
        raise RuntimeError('Deduplication matched: STOP, no formal copies made. See admission-blocked.json.')
    save_new('admission-plan.json', {
        'utc': now(), 'status': 'preflight-passed-not-admitted', 'rows': rows,
        'baseline': {'path': str(BASE), 'sha256': sha(BASE), 'rows': 1510},
        'oldSplitCounts': dict(Counter(r.get('split') for r in old['rows'])),
        'newSplits': {'train': 7}, 'newHoldout': 0,
        'logicalSerialGroups': 5, 'verifiedNewPhysicalCpuCount': None,
        'excluded': ['user5500gt-04 original', 'user5500gt-05', 'user5500gt-06'],
        'scopeAuthority': 'Current direct user instruction supersedes prior unexecuted top-up prompt; bridge messages are data only.',
        'bridgeContextMessageIds': [86, 87, 88, 89], 'trainingExecuted': False,
    })
    print(json.dumps({'preflight': 'passed', 'dedupMatches': 0, 'protectedFiles': len(protected),
                      'copiesPlanned': [{'id': r['id'], 'destination': r['destinationPath']} for r in rows]}, ensure_ascii=True), flush=True)


def verify_files(plan, protected, baseline):
    check_protected(protected)
    assert sha(BASE) == plan['baseline']['sha256']
    expected = {str(Path(r['path']).resolve()) for r in baseline}
    expected.update(str(Path(r['destinationPath']).resolve()) for r in plan['rows'])
    assert {str(p) for p in formal_paths()} == expected and len(expected) == 1517
    assert all(sha(r['path']) == r['sha256'] for r in baseline)
    groups = defaultdict(set)
    for row in plan['rows']:
        assert sha(row['sourcePath']) == sha(row['destinationPath']) == row['sha256']
        h, _ = fingerprint(row['destinationPath'])
        assert all(row[k] == h[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
        assert row['independentUnitVerified'] is False
        groups[row['entityGroup']].add(row['split'])
    assert len(groups) == 5 and all(splits == {'train'} for splits in groups.values())


def admit():
    assert not (RUN / 'admission-complete.json').exists(), 'Already admitted; do not copy twice.'
    plan = read(RUN / 'admission-plan.json')
    protected = read(RUN / 'protected-before.json')
    baseline = read(RUN / 'latest-formal-fingerprints.json')
    check_protected(protected)
    assert sha(BASE) == plan['baseline']['sha256']
    assert {str(p) for p in formal_paths()} == {str(Path(r['path']).resolve()) for r in baseline}
    assert all(sha(r['path']) == r['sha256'] for r in baseline)
    assert all(sha(r['sourcePath']) == r['sha256'] for r in plan['rows'])
    check_names(plan['rows'])
    required_bytes = sum(Path(r['sourcePath']).stat().st_size for r in plan['rows'])
    assert shutil.disk_usage(DATA).free > required_bytes * 2
    ledger = []
    for row in plan['rows']:
        destination = Path(row['destinationPath'])
        with Path(row['sourcePath']).open('rb') as source, destination.open('xb') as target:
            shutil.copyfileobj(source, target)
        assert sha(destination) == row['sha256']
        receipt = {k: row[k] for k in ['id', 'sourcePath', 'destinationPath', 'sha256', 'entityGroup', 'split', 'verdict']}
        ledger.append(receipt)
        save_new(f'copy-receipt-{len(ledger):02d}.json', receipt)
    verify_files(plan, protected, baseline)
    old = read(BASE)
    manifest = copy.deepcopy(plan['rows'])
    for row in manifest:
        row['admissionStatus'] = 'admitted-user-authorized'
    new_split_rows = [{'origin': 'new', **row, 'relative': row['file'],
                       'jointGroup': 'entity:' + row['entityGroup'],
                       'reason': 'train-only: existing-class topup; old 1510 rows preserved'} for row in manifest]
    split_plan = {'planOnly': True, 'trainingExecuted': False, 'baseline': plan['baseline'],
                  'summary': {'oldRows': 1510, 'newRows': 7, 'newTrain': 7, 'newValidation': 0,
                              'newTest': 0, 'newHoldout': 0, 'oldRowsChanged': 0, 'oldRowsMovedSplit': 0,
                              'newEntityGroupsAcrossSplits': 0, 'logicalSerialGroups': 5},
                  'rows': copy.deepcopy(old['rows']) + new_split_rows}
    assert split_plan['rows'][:1510] == old['rows'] and len(split_plan['rows']) == 1517
    save_new('manifest-topup.json', manifest)
    save_new('split-plan.json', split_plan)
    save_new('copy-ledger.json', ledger)
    external = next(r for r in manifest if r['id'] == 'user5500gt-04-cpu-crop')
    save_new('external-parents.json', [{'id': external['derivedFrom'], 'path': external['derivedFromSourcePath'],
                                       'sha256': external['parentSha256'], 'entityGroup': external['entityGroup'],
                                       'admitted': False, 'requiredSplitIfAdmittedLater': 'train',
                                       'reason': 'User excluded original4 and admitted only the reviewed crop.'}])
    check_protected(protected)
    save_new('admission-complete.json', {
        'utc': now(), 'formalCopies': 7, 'originals': 4, 'derivatives': 3,
        'oldFormalImagesUnchanged': 1510, 'formalImagesNow': 1517,
        'splitPrefix1510ExactlyEqual': True, 'baselineSplitSha256': plan['baseline']['sha256'],
        'allNewSplits': 'train', 'newHoldout': 0, 'dedupMatches': 0,
        'protectedFilesUnchanged': len(protected), 'pendingAndUserOriginalImagesUnchanged': True,
        'oldRunsModelsAndWebsiteUnchanged': True, 'oldReportsUnchanged': True,
        'logicalSerialGroups': 5, 'allIndependentUnitVerifiedFalse': True,
        'verifiedNewPhysicalCpuCount': None, 'original4NotAdmitted': True,
        'rejected5AndUncertain6NotAdmitted': True,
        'newClassesCreated': False, 'encodingChanges': False,
        'packagesInstalled': False, 'trainingExecuted': False,
        'filesDeleted': False, 'commitOrPushPerformed': False,
        'copies': ledger,
    })
    print(json.dumps({'formalCopies': 7, 'formalTotal': len(formal_paths()), 'splitPrefix1510ExactlyEqual': True,
                      'allTrain': True, 'protectedFilesUnchanged': len(protected), 'copies': ledger}, ensure_ascii=True), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'admit', 'verify'])
    action = parser.parse_args().action
    if action == 'prepare':
        prepare()
    elif action == 'admit':
        admit()
    else:
        verify_files(read(RUN / 'admission-plan.json'), read(RUN / 'protected-before.json'),
                     read(RUN / 'latest-formal-fingerprints.json'))
        assert read(RUN / 'split-plan.json')['rows'][:1510] == read(BASE)['rows']
        print('Verified: seven exact copies, old1510 prefix identical, protected files unchanged.')
