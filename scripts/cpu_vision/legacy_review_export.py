"""Turn Claude's blind legacy-train readings into the agreed review files (msg 28 protocol).

Inputs: queue.json (blind order, seed 20261121) and readings.tsv (index, observedModel, readText, viewQuality, note).
Outputs in the run dir: legacy-train-review.tsv/json and review-summary.json/md. Never touches images or splits.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

FIELDS = ['image', 'sha256', 'label', 'originalSplit', 'jointGroup', 'verdict', 'issueType', 'readText',
          'observedModel', 'evidenceType', 'evidenceRef', 'viewMethod', 'viewRef', 'reviewer', 'reviewedAt',
          'trainable', 'note']
# Overrides decided after the blind pass (see note column for each reason).
UNREADABLE = {297: 'retailer-label-only', 579: 'multi-object-partial'}
SSPEC_CONFLICT = {164, 315}  # SRN3Y read on both i7-14700 and i7-14700KF; needs Intel ordering-page lookup
WATERMARK = {130, 131, 181, 248, 374, 499, 664}
MISMATCH_FULL_VIEW = {2, 81, 97, 157, 167, 341, 350, 354}
# Validation/test queue (separate blind indices). Masked images whose local EasyOCR read the full SKU
# like Claude did are allowed by the user rule of 2026-11-21; raw OCR output is in masked-ocr-check-valtest.json.
VALTEST_OCR_VERIFIED = {50, 58, 180, 221, 274, 346, 347, 357}
VALTEST_MISMATCH_FULL_VIEW = {138, 261, 289, 362}


def evidence_type(text, note):
    lowered = (text + ' ' + note).lower()
    if 'box sticker' in lowered or 'lga1700' in lowered or 'lga1851' in lowered or 'lga1200' in lowered:
        return 'box-sticker'
    if 'label' in lowered:
        return 'amd-box-label'
    return 'ihs-model-text'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--queue', type=Path, required=True)
    parser.add_argument('--readings', type=Path, required=True)
    parser.add_argument('--run', type=Path, required=True)
    parser.add_argument('--set', choices=['train', 'valtest'], default='train',
                        help='which blind queue the indices belong to (overrides are per queue)')
    args = parser.parse_args()
    valtest = args.set == 'valtest'
    unreadable = {} if valtest else UNREADABLE
    sspec_conflict = set() if valtest else SSPEC_CONFLICT
    watermark = set() if valtest else WATERMARK
    full_view = VALTEST_MISMATCH_FULL_VIEW if valtest else MISMATCH_FULL_VIEW
    prefix = 'legacy-valtest-review' if valtest else 'legacy-train-review'
    queue = json.loads(args.queue.read_text(encoding='utf-8'))
    readings = {}
    for line in args.readings.read_text(encoding='utf-8').splitlines():
        index, observed, text, quality, note = line.split('\t')
        readings[int(index)] = (observed, text, quality, note)
    assert sorted(readings) == list(range(len(queue))), 'every queued image needs exactly one reading'
    reviewed_at = datetime.now(timezone.utc).isoformat(timespec='seconds')

    rows = []
    for item in queue:
        index = item['index']
        observed, text, quality, note = readings[index]
        issue = ''
        if index in unreadable:
            verdict, issue, observed = 'unreadable', unreadable[index], 'unknown'
        elif index in sspec_conflict or quality.startswith('conflict'):
            verdict = 'mismatch'
            issue = 'conflict-sspec' if index in sspec_conflict else quality
        elif quality == 'unreadable':
            verdict, observed = 'unreadable', 'unknown'
        elif observed == item['label']:
            verdict = 'confirmed'
            if index in watermark or quality == 'watermark':
                issue = 'watermark'
            elif quality == 'digital-mask':
                issue = 'digital-mask-ocr-verified' if valtest and index in VALTEST_OCR_VERIFIED else 'digital-mask'
        else:
            verdict, issue = 'mismatch', 'different-sku'
        if index in full_view:
            view_method = 'sheet-2x2 + single original full view'
        elif quality == 'clear':
            view_method = 'sheet-2x2'
        else:
            view_method = 'sheet-2x2 + single original crop (<=4x, coords not logged)'
        rows.append({
            'image': item['relative'].replace('\\', '/'), 'sha256': item['sha256'], 'label': item['label'],
            'originalSplit': item['originalSplit'], 'jointGroup': item['jointGroup'], 'verdict': verdict,
            'issueType': issue, 'readText': text, 'observedModel': observed,
            'evidenceType': evidence_type(text, note) if verdict == 'confirmed' else '',
            'evidenceRef': '', 'viewMethod': view_method,
            'viewRef': f"blind#{index} sheet_{item['sheet']:03d} slot {item['slot']} native {item['size'][0]}x{item['size'][1]}",
            'reviewer': 'claude-visual', 'reviewedAt': reviewed_at,
            'trainable': verdict == 'confirmed' and issue in ('', 'digital-mask-ocr-verified'), 'note': note})

    with open(args.run / f'{prefix}.tsv', 'w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, FIELDS, delimiter='\t', quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        writer.writerows(rows)
    (args.run / f'{prefix}.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')

    per_class = defaultdict(Counter)
    for row in rows:
        per_class[row['label']][row['verdict']] += 1
        per_class[row['label']]['trainable'] += row['trainable']
    summary = {
        'scope': 'legacy pending validation+test images (419)' if valtest else 'legacy pending train images (737); validation/test not reviewed',
        'verdicts': dict(Counter(r['verdict'] for r in rows)),
        'issueTypes': dict(Counter(r['issueType'] for r in rows if r['issueType'])),
        'trainable': sum(r['trainable'] for r in rows),
        'classesWithZeroTrainableFromThisQueue': sorted(k for k, v in per_class.items() if not v['trainable']),
        'perClass': {k: dict(v) for k, v in sorted(per_class.items())},
        'mismatches': [{k: r[k] for k in ('image', 'label', 'observedModel', 'issueType', 'readText', 'note')}
                       for r in rows if r['verdict'] == 'mismatch'],
    }
    (args.run / ('review-summary-valtest.json' if valtest else 'review-summary.json')).write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding='utf-8')
    print(json.dumps({k: summary[k] for k in ('verdicts', 'issueTypes', 'trainable', 'classesWithZeroTrainableFromThisQueue')},
                     ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
