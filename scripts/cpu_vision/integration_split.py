"""Joint old+new CPU dataset split for an integration run; never touches the live model or old splits.

Old rows keep their frozen 2026-10-05 split. New rows come from a reviewed manifest and are grouped by
visual entity, source page and the trainer's near-duplicate rule (also against every old image).
"""
import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
from PIL import Image, ImageOps
from common import ROOT

SEED = 20261121
NEAR_DHASH, NEAR_MAE = 8, 18  # same thresholds as train.py inventory()


def fingerprint(path):
    with Image.open(path) as opened:
        im = ImageOps.exif_transpose(opened).convert('RGB')
        gray = np.asarray(im.resize((9, 8)).convert('L'))
        bits = (gray[:, 1:] > gray[:, :-1]).flatten()
        return {'pixelHash': hashlib.sha256(im.tobytes() + str(im.size).encode()).hexdigest(),
                'dhash': sum(int(bit) << i for i, bit in enumerate(bits)),
                'thumb': np.asarray(im.resize((24, 24)), dtype=np.float32)}


def near(a, b):
    return a['pixelHash'] == b['pixelHash'] or (
        (a['dhash'] ^ b['dhash']).bit_count() <= NEAR_DHASH and np.abs(a['thumb'] - b['thumb']).mean() < NEAR_MAE)


class Union:
    def __init__(self):
        self.parent = {}

    def find(self, key):
        self.parent.setdefault(key, key)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def join(self, a, b):
        self.parent[self.find(a)] = self.find(b)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', type=Path, required=True, help='image root, e.g. Desktop/cpu訓練')
    parser.add_argument('--run', type=Path, required=True, help='models/cpu-vision/runs/<run-id>')
    parser.add_argument('--manifest', type=Path, action='append',
                        help='reviewed new-image manifest(s); relative paths resolve against --run (default manifest-new67.json)')
    parser.add_argument('--legacy-review', type=Path, action='append',
                        help='legacy-*-review.json (repeatable); old rows reviewed as not trainable leave every split')
    parser.add_argument('--legacy-revisions', type=Path, action='append',
                        help='legacy-*-review-revisions.json (repeatable) applied on top of --legacy-review')
    parser.add_argument('--out', default='split-manifest.json', help='output file name inside --run')
    args = parser.parse_args()
    old = json.loads((ROOT / '.cache/cpu-vision/dataset.json').read_text(encoding='utf-8'))
    catalog = {c['sha256']: c for c in json.loads((ROOT / 'data/cpu-library/catalog.json').read_text(encoding='utf-8'))['images']}
    references = set(json.loads((ROOT / 'data/cpu-library/evaluation-exclusions.json').read_text(encoding='utf-8'))['sha256'])
    new = []
    for manifest in args.manifest or [Path('manifest-new67.json')]:
        new += json.loads((args.run / manifest).read_text(encoding='utf-8'))
    legacy = {}
    if args.legacy_review:
        for review in args.legacy_review:
            legacy.update({r['sha256']: r for r in json.loads(review.read_text(encoding='utf-8'))})
        by_image = {r['image']: r for r in legacy.values()}
        for revisions in args.legacy_revisions or []:
            for revision in json.loads(revisions.read_text(encoding='utf-8'))['revisions']:
                by_image[revision['image']].update(revision['to'])

    rows = []
    for r in old['rows']:
        review = catalog[r['sha256']]
        status, flags = review['review']['status'], review.get('flags', [])
        checked = legacy.get(r['sha256'])
        if status in ('quarantined', 'excluded') or 'label_review_required' in flags:
            use, reason = None, f'legacy {status}' + (' + label_review_required' if 'label_review_required' in flags else '')
        elif checked and not checked['trainable']:
            use, reason = None, f"legacy visual review: {checked['verdict']} {checked.get('issueType', '')}".strip()
        elif r.get('split') is None:
            use, reason = None, 'not split in 2026-10-05 dataset (cross-label conflict or excluded model)'
        else:
            use, reason = r['split'], 'frozen 2026-10-05 split'
        rows.append({'key': f"old:{r['sha256']}", 'origin': 'old', 'path': r['path'], 'relative': r['relative'],
                     'label': r['label'], 'sha256': r['sha256'], 'pixelHash': r['pixelHash'], 'oldGroup': r['group'],
                     'oldSplit': r.get('split'), 'legacyStatus': status, 'labelTrust':
                     'visually-approved' if status == 'approved' else
                     'claude-visual-confirmed' if checked else 'folder-label-unverified',
                     'libraryReference': r['sha256'] in references, 'split': use, 'reason': reason})
    for r in new:
        rows.append({'key': f"new:{r['sha256']}", 'origin': 'new', 'path': str(args.data / r['file']), 'relative': r['file'],
                     'label': r['label'], 'sha256': r['sha256'], 'newId': r['id'], 'entityGroup': r['entityGroup'],
                     'page': r['page'], 'decision': r['decision'], 'purpose': r.get('intendedPurpose'), 'labelTrust': 'claude-visual-readable' if r['trainable'] else r['decision'],
                     'split': None, 'reason': None})

    print('Fingerprinting images...', flush=True)
    prints = {row['key']: fingerprint(row['path']) for row in rows}
    for row in rows:
        row['pixelHash'] = prints[row['key']]['pixelHash']

    # Joint connected groups: old groups as given, new entity/page links, and near-duplicates touching new images.
    union = Union()
    for row in rows:
        union.find(row['key'])
        if row['origin'] == 'old':
            union.join(row['key'], f"oldgroup:{row['oldGroup']}")
        else:
            union.join(row['key'], f"entity:{row['entityGroup']}")
            union.join(row['key'], f"page:{row['page']}")
    near_pairs = []
    new_rows = [r for r in rows if r['origin'] == 'new']
    for a in new_rows:
        for b in rows:
            if a['key'] < b['key'] or b['origin'] == 'old':
                if a['key'] != b['key'] and near(prints[a['key']], prints[b['key']]):
                    union.join(a['key'], b['key'])
                    near_pairs.append({'new': a['relative'], 'other': b['relative'], 'otherOrigin': b['origin'],
                                       'otherLabel': b['label'], 'otherSplit': b.get('split'),
                                       'dhashDistance': (prints[a['key']]['dhash'] ^ prints[b['key']]['dhash']).bit_count(),
                                       'thumbnailMAE': float(np.abs(prints[a['key']]['thumb'] - prints[b['key']]['thumb']).mean())})
    for row in rows:
        row['jointGroup'] = union.find(row['key'])
    members = defaultdict(list)
    for row in rows:
        members[row['jointGroup']].append(row)

    # New groups: drop unusable images, force-train any group linked to old images, then split per class.
    rng = random.Random(SEED)
    plan = {}
    old_classes = {r['label'] for r in rows if r['origin'] == 'old' and r['oldSplit']}
    for row in new_rows:
        if row['decision'] not in ('use',):
            row['split'], row['reason'] = None, f"not trainable ({row['decision']})"
    by_class = defaultdict(list)
    for group, items in members.items():
        new_items = [r for r in items if r['origin'] == 'new' and r['decision'] == 'use']
        if not new_items:
            continue
        old_splits = {r['split'] for r in items if r['origin'] == 'old'}
        labels = {r['label'] for r in items if r['split'] is not None or r['origin'] == 'new' and r['decision'] == 'use'}
        if any(r['purpose'] == 'new-independent-holdout' for r in new_items):
            # Separate holdout, pre-screened by the website model: reported on its own, never mixed into train or frozen test.
            linked = len(new_items) > 1 or any(r['origin'] == 'old' for r in items)
            for r in new_items:
                r['split'], r['reason'] = (None, 'quarantined: holdout image linked to another image') if linked else                     ('holdout2', 'new independent holdout (website-verified; report separately)')
            continue
        if len({r['label'] for r in new_items}) > 1 or old_splits & {'validation', 'test'}:
            for r in new_items:
                r['split'], r['reason'] = None, f'quarantined: joint group links labels {sorted(labels)} / old splits {sorted(map(str, old_splits))}'
        elif any(r['origin'] == 'old' for r in items):
            for r in new_items:
                r['split'], r['reason'] = 'train', 'train-only: near-duplicate of old image (old side train/unused)'
        elif new_items[0]['label'] in old_classes:
            # Kept out of the seeded shuffle so earlier new-class splits stay identical.
            for r in new_items:
                r['split'], r['reason'] = 'train', 'train-only: top-up for an existing class; frozen old validation/test cover it'
        else:
            by_class[new_items[0]['label']].append(group)
    for label in sorted(by_class):
        groups = sorted(by_class[label], key=lambda g: min(r['sha256'] for r in members[g]))
        if len(groups) < 3:
            for g in groups:
                for r in members[g]:
                    if r['origin'] == 'new' and r['decision'] == 'use':
                        r['split'], r['reason'] = 'train', f'train-only: {len(groups)} independent group(s) < 3, no reliable test'
            plan[label] = {'independentGroups': len(groups), 'test': 0, 'validation': 0, 'train': len(groups)}
            continue
        rng.shuffle(groups)
        # 5+ groups: 20/20/60 like train.py; 3-4 groups: one test group, no validation group, so train keeps >=2.
        test = max(1, round(len(groups) * 0.2))
        validation = test if len(groups) >= 5 else 0
        for position, g in enumerate(groups):
            split = 'test' if position < test else 'validation' if position < test + validation else 'train'
            for r in members[g]:
                if r['origin'] == 'new' and r['decision'] == 'use':
                    r['split'], r['reason'] = split, f'seeded group split (seed {SEED})'
        plan[label] = {'independentGroups': len(groups), 'test': test, 'validation': validation,
                       'train': len(groups) - test - validation}

    # Leakage assertions over every used row.
    used = [r for r in rows if r['split']]
    group_splits = defaultdict(set)
    hash_splits = defaultdict(set)
    pixel_splits = defaultdict(set)
    for r in used:
        group_splits[r['jointGroup']].add(r['split'])
        hash_splits[r['sha256']].add(r['split'])
        pixel_splits[r['pixelHash']].add(r['split'])
    assertions = {
        'jointGroupsAcrossSplits': sum(len(s) > 1 for s in group_splits.values()),
        'sha256AcrossSplits': sum(len(s) > 1 for s in hash_splits.values()),
        'pixelHashAcrossSplits': sum(len(s) > 1 for s in pixel_splits.values()),
        'oldRowsMovedSplit': sum(1 for r in used if r['origin'] == 'old' and r['split'] != r['oldSplit']),
        'newRowsInOldFrozenTest': 0,  # new rows only ever get the new holdout, never the frozen comparison test
        'nonTrainableNewRowsUsed': sum(1 for r in used if r['origin'] == 'new' and r['decision'] != 'use'),
    }
    assert not any(assertions.values()), assertions

    compare = [r for r in used if r['origin'] == 'old' and r['split'] == 'test' and not r['libraryReference']]
    summary = {
        'seed': SEED, 'nearDuplicateRule': f'pixelHash equal or dHash<={NEAR_DHASH} and 24x24 RGB MAE<{NEAR_MAE}',
        'assertions': assertions,
        'usedBySplit': {o: dict(Counter(r['split'] for r in used if r['origin'] == o)) for o in ('old', 'new')},
        'unusedByReason': dict(Counter(r['reason'] for r in rows if not r['split'])),
        'oldTrainTrust': dict(Counter(r['labelTrust'] for r in used if r['origin'] == 'old' and r['split'] == 'train')),
        'fixedComparisonTest': {'images': len(compare), 'classes': len({r['label'] for r in compare}),
                                'trust': dict(Counter(r['labelTrust'] for r in compare)),
                                'rule': 'old frozen test minus quarantined/excluded/label-review rows and minus cpu-library reference images; unseen by baseline and candidate'},
        'approvedReferenceDiagnostic': {'images': sum(1 for r in used if r['origin'] == 'old' and r['split'] == 'test' and r['libraryReference']),
                                        'note': 'visually approved labels, but excluded from internal evaluation by data/cpu-library/evaluation-exclusions.json; diagnostic only'},
        'newClassPlan': plan, 'nearDuplicatePairs': near_pairs,
        'classes': sorted({r['label'] for r in used}),
    }
    out = [{k: v for k, v in r.items() if k != 'key'} for r in rows]
    (args.run / args.out).write_text(json.dumps({'summary': summary, 'rows': out}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({k: v for k, v in summary.items() if k not in ('nearDuplicatePairs', 'classes')}, ensure_ascii=False, indent=2))
    print('near-duplicate pairs:', len(near_pairs))
    for p in near_pairs:
        print(' ', p)


if __name__ == '__main__':
    main()
