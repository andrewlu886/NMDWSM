"""Copy the eight explicitly authorized i9-13900KF images; never train or alter old records."""
import argparse
import copy
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
RUN = Path(__file__).resolve().parent
ROOT = RUN.parents[3]
REVIEW = ROOT / 'reports/cpu-user-13900kf-review-20261122'
sys.path.insert(0, str(REVIEW))
from review_fingerprints import compare, fingerprint, read, sha

DATA = Path('C:/Users/leo20/Desktop/cpu訓練')
MODEL = 'i9-13900KF'
MODEL_DIR = DATA / MODEL
PENDING = DATA / '_待審_FB'
BASE_SPLIT = ROOT / 'models/cpu-vision/runs/20261121-newbatch67/split-manifest-v4.json'
IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}
GROUP = 'user13900kf-08:L324E903'


def now():
    return datetime.now(timezone.utc).isoformat()


def save_new(name, value):
    with (RUN / name).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def formal_images():
    return sorted(p.resolve() for p in DATA.rglob('*') if p.is_file()
                  and p.suffix.lower() in IMAGE_EXTENSIONS
                  and not p.relative_to(DATA).parts[0].startswith('_'))


def protected_files():
    roots = [ROOT / 'models/cpu-vision', REVIEW,
             ROOT / 'scripts/cpu_vision', ROOT / 'src/services/cpu-vision', PENDING]
    result = set()
    for root in roots:
        for path in root.rglob('*'):
            if path.is_file() and RUN not in path.resolve().parents:
                result.add(path.resolve())
    for relative in ['.cache/cpu-vision/dataset.json', 'data/cpu-library/catalog.json',
                     'data/cpu-library/evaluation-exclusions.json', 'public/AiService.js',
                     'public/server.js', 'public/valuation.html']:
        path = ROOT / relative
        if path.exists():
            result.add(path.resolve())
    return result


def protected_snapshot():
    return {str(path): sha(path) for path in sorted(protected_files())}


def check_protected(snapshot):
    assert set(snapshot) == {str(p) for p in protected_files()}, 'Protected file inventory changed; stop.'
    assert all(sha(path) == expected for path, expected in snapshot.items()), 'Protected file changed; stop.'


def check_free_names(rows):
    for row in rows:
        destination = Path(row['destinationPath'])
        assert destination.parent.is_dir(), 'Missing existing category; do not create one.'
        assert MODEL_DIR.resolve() in destination.resolve().parents
        collisions = [p.name for p in destination.parent.iterdir()
                      if p.name.casefold() == destination.name.casefold()
                      or p.stem.casefold() == destination.stem.casefold()]
        assert not collisions, 'Filename collision; stop: ' + str(destination) + ' ' + repr(collisions)


def build_rows():
    eligibility = read(REVIEW / 'current-eligibility-after-crop-10.json')
    assert eligibility['eligibleOriginals'] == [1, 3, 4, 8, 9, 10]
    assert eligibility['derivativesOnly'] == ['8-crop', '10-crop']
    assert eligibility['entityGroup'] == GROUP
    request = {r['attachmentNumber']: r for r in read(REVIEW / 'review-request.json')['rows']}
    reviewed = {r['attachmentNumber']: r for r in read(REVIEW / 'claude-review-v7.json')['rows']}
    categories = {p.name for p in MODEL_DIR.iterdir() if p.is_dir()}
    assert categories == {'盒裝', '散片'}, 'Unexpected folder structure; report before changing it.'
    last = {}
    for category in categories:
        numbers = []
        for path in (MODEL_DIR / category).iterdir():
            if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS:
                match = re.fullmatch(re.escape(MODEL + '_' + category + '_') + r'(\d+)\.[^.]+', path.name)
                assert match, 'Unexpected existing naming convention; stop: ' + str(path)
                numbers.append(int(match[1]))
        last[category] = max(numbers, default=0)
    rows = []
    for number, crop in [(1, False), (3, False), (4, False), (9, False),
                         (8, False), (10, False), (8, True), (10, True)]:
        q, cr = request[number], reviewed[number]
        assert cr['formallyIncludable'] and cr['claudeVerdict'] in {'pass', 'pass-same-group'}
        assert cr.get('originalDownloadConfirmedByUser') or q.get('sourceDownloadedOriginalConfirmedByUser')
        reading = cr['claudeReading']
        assert reading['sku'] == MODEL and reading['sSpec'] == 'SRMBJ' and reading['fpoStatus'] == 'confirmed'
        derived = None
        if crop:
            derived = next(d for d in q['derivedImages'] if d['id'].endswith('-cpu-crop'))
            reviewed_derived = next((d for d in cr.get('derivedImages', []) if d['sha256'] == derived['sha256']), None)
            verdict = (reviewed_derived or derived).get('claudeVerdict')
            assert verdict == 'pass-derivative'
            source = Path(derived['path'])
            expected = derived
        else:
            source = Path(q['stagedPath'])
            expected = q
            verdict = cr['claudeVerdict']
        assert PENDING.resolve() in source.resolve().parents
        h, _ = fingerprint(source)
        assert all(h[k] == expected[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
        assert source.suffix.lower() == '.png', 'Preserve original format; do not convert.'
        category = '散片' if number in [1, 3, 4, 9] else '盒裝'
        last[category] += 1
        destination = MODEL_DIR / category / f'{MODEL}_{category}_{last[category]:03d}{source.suffix}'
        entity = GROUP if number in [8, 10] else f'user13900kf-{number:02d}:' + reading['fpo']
        row = {
            'id': f'user13900kf-{number:02d}' + ('-cpu-crop' if crop else ''),
            'attachmentNumber': number, 'isDerived': crop,
            'label': MODEL, 'targetModel': MODEL,
            'kind': '盒裝開窗裁切' if crop else '完整裸片實拍' if category == '散片' else '盒裝開窗',
            'storageCategory': category, 'sourcePath': str(source), 'destinationPath': str(destination),
            'file': destination.relative_to(DATA).as_posix(), 'path': str(destination),
            **{k: v for k, v in h.items() if k != 'path'},
            'postUrl': cr['postUrl'], 'page': cr['postUrl'], 'sourceUrls': [cr['postUrl']],
            'postDate': cr.get('postDate'), 'sourceDownloadedOriginalConfirmedByUser': True,
            'imageToPageMatchVerified': False,
            'reading': copy.deepcopy(reading), 'entityGroup': entity,
            'claudeVerdict': verdict, 'claudeReviewStatus': 'reviewed',
            'claudeReviewRecord': str(REVIEW / 'claude-review-v7.json') if number != 10 or not crop
                                  else str(REVIEW / 'claude-crop-10.json'),
            'decision': 'use', 'formallyIncludable': True, 'trainable': True, 'split': 'train',
            'intendedPurpose': 'existing-class-train-topup',
            'trainingExecuted': False, 'independentUnitVerified': False,
            'countsAsIndependentCpu': False if crop or number == 10 else None,
            'countsAsNewIndependentCpu': False if crop or number == 10 else None,
            'userAuthorizedAdmission': True, 'internalProjectUseOnly': True,
        }
        if crop:
            parent = next(r for r in rows if r['attachmentNumber'] == number and not r['isDerived'])
            row.update({'derivedFrom': parent['id'], 'derivedFromPath': parent['destinationPath'],
                        'derivedFromSourcePath': parent['sourcePath'], 'parentSha256': parent['sha256'],
                        'cropBoxXYXY': derived['cropBoxXYXY'],
                        'derivativeReviewRecord': str(REVIEW / ('claude-review-v7.json' if number == 8 else 'claude-crop-10.json')),
                        'mustShareSplitWith': parent['id'],
                        'resized': False, 'retouched': False})
            # Verify the already-reviewed crop without creating or modifying any image.
            from PIL import Image, ImageOps
            with Image.open(parent['sourcePath']) as original, Image.open(source) as cropped:
                region = ImageOps.exif_transpose(original).convert('RGB').crop(tuple(derived['cropBoxXYXY']))
                actual = ImageOps.exif_transpose(cropped).convert('RGB')
                assert region.size == actual.size and region.tobytes() == actual.tobytes()
            row['cropPixelsEqualOriginalRegion'] = True
        rows.append(row)
    check_free_names(rows)
    return rows


def prepare():
    assert not (RUN / 'admission-plan.json').exists(), 'Preflight already exists; do not overwrite.'
    rows = build_rows()
    protected = protected_snapshot()
    paths = formal_images()
    assert len(paths) == 1502, 'Latest formal inventory differs from the authorized baseline; report before admission.'
    historical = {str(Path(r['path']).resolve()): r for r in read(REVIEW / 'baseline-fingerprints.json')}
    assert {str(p) for p in paths} == set(historical)
    # Fresh decode of every latest formal image: no thumbnail or fingerprint cache reuse.
    references = []
    for i, path in enumerate(paths):
        h, thumb = fingerprint(path)
        assert h['sha256'] == historical[str(path)]['sha256'], 'An old image changed; stop.'
        references.append((h, thumb))
        if (i + 1) % 300 == 0:
            print(json.dumps({'freshlyDecoded': i + 1, 'total': len(paths)}), flush=True)
    all_pairs, matches, new_refs = [], [], []
    for row in rows:
        candidate = fingerprint(row['sourcePath'])
        baseline_pairs = compare(candidate, references)
        batch_pairs = compare(candidate, new_refs)
        all_pairs.append({'id': row['id'], 'formalPairs': baseline_pairs, 'newBatchPairs': batch_pairs})
        matches += [{'id': row['id'], 'scope': scope, **p} for scope, pairs in
                    [('formal', baseline_pairs), ('new-batch', batch_pairs)] for p in pairs if p['matchesThreshold']]
        new_refs.append(candidate)
    save_new('latest-formal-fingerprints.json', [r[0] for r in references])
    save_new('dedup-audit.json', {'utc': now(), 'freshFormalImagesDecoded': len(paths),
                                'cacheReused': False, 'shaOrPixelExactOrDhashMax': 8,
                                'mae24RgbStrictlyLessThan': 18, 'matches': matches, 'comparisons': all_pairs})
    assert not matches, 'Deduplication matches found; report before copying.'
    baseline_split = read(BASE_SPLIT)
    assert len(baseline_split['rows']) == 1502
    assert {r['sha256'] for r in baseline_split['rows']} == {h['sha256'] for h, _ in references}
    assert any(r['label'] == MODEL and r.get('split') for r in baseline_split['rows'])
    baseline_info = {'path': str(BASE_SPLIT), 'sha256': sha(BASE_SPLIT),
                     'rows': 1502, 'counts': dict(Counter(r.get('split') for r in baseline_split['rows']))}
    classification = {
        'existingCategories': ['盒裝', '散片'], 'newCategoriesCreated': [],
        'recommendation': '完整裸片實拍存既有散片；盒裝開窗原圖與其裁切存既有盒裝，以 manifest.kind 區分，不把裁切算成完整裸片。',
        'modelClassUnchanged': MODEL,
        'extensionPolicy': 'Keep PNG encoding and .png extension; only destination copies get the existing model_category_sequence naming.',
        'fileNamingConflicts': [],
    }
    plan = {'utc': now(), 'status': 'preflight-passed-not-copied', 'rows': rows,
            'classification': classification, 'baselineSplit': baseline_info,
            'splitRule': 'integration_split.py: existing-class topups train-only; frozen old rows unchanged',
            'holdoutRecommendation': 'None for this batch; no holdout assigned.',
            'logicalEntityGroups': 5, 'groupedAsOneCpu': ['user13900kf-08', 'user13900kf-08-cpu-crop',
                                                        'user13900kf-10', 'user13900kf-10-cpu-crop'],
            'independenceLimit': 'Five conservative FPO-linked groups, not five proven new physical CPUs; historical identifiers incomplete.',
            'excludedAttachments': {'uncertain': [5, 7], 'rejected': [2, 6]},
            'pendingFilesUnchangedRequired': True, 'trainingExecuted': False,
            'bridgeMessagesRead': [70, 71]}
    save_new('protected-before.json', protected)
    save_new('classification.json', classification)
    save_new('admission-plan.json', plan)
    check_protected(protected)
    assert paths == formal_images()
    print(json.dumps({'status': plan['status'], 'freshFormalImagesDecoded': len(paths), 'dedupMatches': len(matches),
                      'copyPlan': [{'id': r['id'], 'destination': r['destinationPath'], 'split': r['split']} for r in rows]}, ensure_ascii=True), flush=True)


def verify_files(plan, protected, baseline):
    check_protected(protected)
    assert all(sha(r['path']) == r['sha256'] for r in baseline)
    expected_paths = {str(Path(r['path']).resolve()) for r in baseline}
    expected_paths.update(str(Path(r['destinationPath']).resolve()) for r in plan['rows'])
    assert {str(p) for p in formal_images()} == expected_paths
    for row in plan['rows']:
        assert sha(row['sourcePath']) == row['sha256'] == sha(row['destinationPath'])
        actual, _ = fingerprint(row['destinationPath'])
        assert all(actual[k] == row[k] for k in ['sha256', 'pixelHash', 'dhash', 'width', 'height'])
    groups = defaultdict(set)
    for r in plan['rows']:
        groups[r['entityGroup']].add(r['split'])
    assert len(groups) == 5 and all(s == {'train'} for s in groups.values())
    assert len([r for r in plan['rows'] if r['entityGroup'] == GROUP]) == 4


def admit():
    assert not (RUN / 'admission-complete.json').exists(), 'Already admitted; never copy twice.'
    plan = read(RUN / 'admission-plan.json')
    protected = read(RUN / 'protected-before.json')
    baseline = read(RUN / 'latest-formal-fingerprints.json')
    check_protected(protected)
    assert {str(p) for p in formal_images()} == {str(Path(r['path']).resolve()) for r in baseline}
    assert all(sha(r['path']) == r['sha256'] for r in baseline)
    check_free_names(plan['rows'])
    assert all(sha(r['sourcePath']) == r['sha256'] for r in plan['rows'])
    baseline_split = read(BASE_SPLIT)
    assert sha(BASE_SPLIT) == plan['baselineSplit']['sha256']
    ledger = []
    # Exclusive creation prevents overwrites even if a filename appears after preflight.
    for row in plan['rows']:
        destination = Path(row['destinationPath'])
        with Path(row['sourcePath']).open('rb') as source, destination.open('xb') as target:
            import shutil
            shutil.copyfileobj(source, target)
        assert sha(destination) == row['sha256']
        ledger.append({'id': row['id'], 'sourcePath': row['sourcePath'], 'destinationPath': str(destination),
                       'sha256': row['sha256'], 'split': row['split']})
        save_new(f'copy-receipt-{len(ledger):02d}.json', ledger[-1])
    verify_files(plan, protected, baseline)
    manifest = copy.deepcopy(plan['rows'])
    for row in manifest:
        row['admissionStatus'] = 'admitted-user-authorized'
    save_new('manifest-topup.json', manifest)
    old_rows = copy.deepcopy(baseline_split['rows'])
    new_rows = []
    for row in manifest:
        new_rows.append({'origin': 'new', **row, 'relative': row['file'],
                         'jointGroup': 'entity:' + row['entityGroup'], 'reason': 'train-only: top-up for an existing class; old rows frozen'})
    split_plan = {
        'planOnly': True, 'trainingExecuted': False, 'baseline': plan['baselineSplit'],
        'summary': {'oldRows': len(old_rows), 'newRows': len(new_rows), 'newTrain': 8,
                    'newValidation': 0, 'newTest': 0, 'newHoldout': 0,
                    'oldRowsMovedSplit': 0, 'oldRowsChanged': 0, 'entityGroupsAcrossSplits': 0,
                    'logicalNewGroups': 5, 'countGroup8AsOneCpu': True},
        'rows': old_rows + new_rows,
    }
    assert split_plan['rows'][:len(old_rows)] == baseline_split['rows']
    save_new('split-plan.json', split_plan)
    save_new('copy-ledger.json', ledger)
    save_new('admission-complete.json', {
        'utc': now(), 'copies': 8, 'originals': 6, 'derivatives': 2,
        'completeBareOriginals': [1, 3, 4, 9], 'boxWindowOriginals': [8, 10],
        'oldFormalImagesUnchanged': len(baseline), 'newFormalTotal': len(baseline) + 8,
        'pendingAllFilesUnchanged': True, 'oldReviewFilesAndRunsUnchanged': True,
        'liveModelAndSiteFilesUnchanged': True, 'protectedFileCount': len(protected),
        'freshDedupBaselineCount': len(baseline), 'formalImageMatches': 0, 'newBatchImageMatches': 0,
        'logicalEntityGroups': 5, 'verifiedNewPhysicalCpuCount': None,
        'group8FourImagesCountAsOneCpu': True, 'allNewSplits': 'train',
        'oldSplitRowsPreservedExactly': 1502, 'holdoutCreated': False,
        'packagesInstalled': False, 'trainingExecuted': False,
        'commitOrPushPerformed': False, 'newCategoriesCreated': False,
        'newManifest': str(RUN / 'manifest-topup.json'), 'newSplitPlan': str(RUN / 'split-plan.json'),
    })
    print(json.dumps({'copies': len(ledger), 'oldImagesUnchanged': len(baseline), 'formalImagesNow': len(formal_images()),
                      'allTrain': True, 'entityGroups': 5, 'pendingAndOldRunsUnchanged': True}, ensure_ascii=True))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'admit', 'verify'])
    action = parser.parse_args().action
    if action == 'prepare':
        prepare()
    elif action == 'admit':
        admit()
    else:
        verify_files(read(RUN / 'admission-plan.json'), read(RUN / 'protected-before.json'), read(RUN / 'latest-formal-fingerprints.json'))
        print('Verification passed: eight exact copies, 1502 old images and protected files unchanged.')
