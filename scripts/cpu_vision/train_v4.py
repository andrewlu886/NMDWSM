"""Train a candidate CPU head on a reviewed integration split; never touches the live model in models/cpu-vision.

Frozen MobileNetV3 features + identity/family/brand heads, as in train.py. Calibration and the OCR fusion policy use
validation only. The baseline (live model.pt) and the candidate are scored on the same frozen comparison test with the
current decide() rules; new-class test and holdout2 are reported separately.
"""
import argparse
import hashlib
import json
import os
import random
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import torch
from PIL import Image, ImageOps
from common import ROOT, MODEL_DIR, backbone, image_tensor, family, brand, decide
from train import metrics

SEED = 20261122
TEMPERATURES = [0.5, 0.75, 1, 1.5, 2, 3, 5, 8]
LOW_SCORE = 0.5  # agreed with Codex (msg 12): top1 ranking score below this counts as low confidence


def save_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def fit_head(features, targets, masks, classes, epochs, patience):
    head = torch.nn.Linear(960, classes)
    optimizer = torch.optim.AdamW(head.parameters(), lr=0.01, weight_decay=0.1)
    counts = torch.bincount(targets[masks['train']], minlength=classes).float()
    loss_fn = torch.nn.CrossEntropyLoss(weight=1 / counts.clamp_min(1).sqrt())
    best, best_epoch, state = float('inf'), 0, None
    for epoch in range(epochs):
        optimizer.zero_grad()
        loss = loss_fn(head(features[masks['train']]), targets[masks['train']])
        loss.backward()
        optimizer.step()
        with torch.no_grad():
            value = torch.nn.functional.cross_entropy(head(features[masks['validation']]), targets[masks['validation']]).item()
        if value < best:
            best, best_epoch = value, epoch
            state = {k: v.detach().clone() for k, v in head.state_dict().items()}
        if epoch - best_epoch > patience:
            break
    head.load_state_dict(state)
    head.eval()
    with torch.no_grad():
        logits = head(features).detach()
    temperature = min(TEMPERATURES, key=lambda t: torch.nn.functional.cross_entropy(
        logits[masks['validation']] / t, targets[masks['validation']]).item())
    return head, (logits / temperature).softmax(1).numpy(), temperature, best_epoch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--split', type=Path, required=True, help='split-manifest-v4.json')
    parser.add_argument('--out', type=Path, required=True, help='models/cpu-vision/runs/<run-id>')
    args = parser.parse_args()
    assert args.out.resolve() != MODEL_DIR.resolve(), 'refusing to write into the live model directory'
    started = time.monotonic()
    random.seed(SEED); np.random.seed(SEED); torch.manual_seed(SEED)
    os.environ['TORCH_HOME'] = str(ROOT / '.cache' / 'cpu-vision' / 'torch')
    split = json.loads(args.split.read_text(encoding='utf-8'))
    rows = [r for r in split['rows'] if r['split'] in ('train', 'validation', 'test', 'holdout2')]
    for r in rows:
        r['sha256'] = hashlib.sha256(Path(r['path']).read_bytes()).hexdigest() if r['origin'] == 'new' else r['sha256']
    labels = sorted({r['label'] for r in rows if r['split'] == 'train'})
    missing = sorted({r['label'] for r in rows} - set(labels))
    assert not missing, f'classes without train images: {missing}'
    print(f'{len(rows)} images, {len(labels)} classes', flush=True)

    # Features: frozen ImageNet backbone, cached per sha in the run directory.
    net = backbone(pretrained=True)
    cache_path = args.out / 'features.pt'
    cache = torch.load(cache_path, weights_only=True) if cache_path.exists() else {}
    todo = [r for r in rows if r['sha256'] not in cache]
    with torch.inference_mode():
        for offset in range(0, len(todo), 24):
            batch = todo[offset:offset + 24]
            out = net(torch.stack([image_tensor(Image.open(r['path'])) for r in batch]))
            for r, f in zip(batch, out):
                cache[r['sha256']] = f.clone()
            if offset % 240 == 0:
                print(f'Features {offset}/{len(todo)}', flush=True)
    args.out.mkdir(parents=True, exist_ok=True)
    torch.save(cache, cache_path)
    features = torch.stack([cache[r['sha256']] for r in rows])
    masks = {name: torch.tensor([r['split'] == name for r in rows]) for name in ['train', 'validation', 'test', 'holdout2']}

    targets = torch.tensor([labels.index(r['label']) for r in rows])
    head, probabilities, temperature, best_epoch = fit_head(features, targets, masks, len(labels), 600, 70)
    families = sorted({family(l) for l in labels})
    family_head, family_probabilities, family_temperature, _ = fit_head(
        features, torch.tensor([families.index(family(r['label'])) for r in rows]), masks, len(families), 400, 50)
    brands = ['AMD', 'Intel']
    brand_head, brand_probabilities, brand_temperature, _ = fit_head(
        features, torch.tensor([brands.index(brand(r['label'])) for r in rows]), masks, 2, 400, 50)

    # OCR for held-out images: shared cache is read-only; new readings go to the run directory.
    import easyocr
    shared = json.loads((ROOT / '.cache/cpu-vision/ocr.json').read_text(encoding='utf-8'))
    ocr_path = args.out / 'ocr.json'
    ocr = json.loads(ocr_path.read_text(encoding='utf-8')) if ocr_path.exists() else {}
    reader = easyocr.Reader(['en'], gpu=False, model_storage_directory=str(MODEL_DIR / 'ocr'), download_enabled=False, verbose=False)
    heldout = [r for r in rows if r['split'] != 'train']
    for i, r in enumerate(heldout):
        if r['sha256'] in ocr or r['sha256'] in shared:
            continue
        with Image.open(r['path']) as opened:
            im = ImageOps.exif_transpose(opened).convert('RGB')
        im.thumbnail((1280, 1280))
        ocr[r['sha256']] = [[t, float(s)] for _, t, s in reader.readtext(np.asarray(im), canvas_size=1280, workers=0)]
        if i % 20 == 0:
            save_json(ocr_path, ocr)
            print(f'OCR {i}/{len(heldout)}', flush=True)
    save_json(ocr_path, ocr)
    ocr_all = {**shared, **ocr}
    for r in rows:
        r['relative'] = r['relative'].replace('\\', '/')

    def subset(mask_name, keep=lambda r: True):
        index = [i for i, r in enumerate(rows) if r['split'] == mask_name and keep(r)]
        return index, [rows[i] for i in index]

    val_index, val_rows = subset('validation')
    options = []
    for top_k in [1, 3, 5]:
        for confidence in [0.3, 0.4, 0.5, 0.6, 0.75, 0.9]:
            for allow_family in [False, True]:
                for allow_brand in [False, True]:
                    policy = {'topK': top_k, 'ocrMinConfidence': confidence, 'enabled': True, 'allowFamily': allow_family,
                              'familyMinProbability': 0.5, 'allowBrand': allow_brand, 'brandMinProbability': 0.7}
                    result = metrics(probabilities[val_index], labels, val_rows, ocr_all, policy,
                                     family_probabilities[val_index], families, brand_probabilities[val_index], brands)['fusion']
                    if result['accepted'] >= 20 and result['precision'] >= 0.9:
                        options.append((result['coverage'], policy))
    policy = max(options, key=lambda item: item[0])[1] if options else {'topK': 1, 'ocrMinConfidence': 0.9, 'enabled': False}

    def evaluate(index, subset_rows, prob, fam, br, labs, fams):
        return metrics(prob[index], labs, subset_rows, ocr_all, policy_used,
                       fam[index], fams, br[index], brands) if subset_rows else None

    sets = {
        'fixedComparisonTest': subset('test', lambda r: r['origin'] == 'old' and not r.get('libraryReference')),
        'approvedReferenceDiagnostic': subset('test', lambda r: r['origin'] == 'old' and r.get('libraryReference')),
        'newClassTest': subset('test', lambda r: r['origin'] == 'new'),
        'holdout2': subset('holdout2'),
        'validation': (val_index, val_rows),
    }
    policy_used = policy
    candidate = {name: evaluate(i, s, probabilities, family_probabilities, brand_probabilities, labels, families)
                 for name, (i, s) in sets.items()}

    # Baseline: live checkpoint and its own validated policy, same images, same decide() rules.
    live = json.loads((MODEL_DIR / 'metadata.json').read_text(encoding='utf-8'))
    checkpoint = torch.load(MODEL_DIR / 'model.pt', map_location='cpu', weights_only=True)
    old_net = backbone(); old_net.load_state_dict(checkpoint['backbone'])
    heads = {}
    for key, size in [('head', len(live['labels'])), ('familyHead', len(live['families'])), ('brandHead', 2)]:
        heads[key] = torch.nn.Linear(960, size); heads[key].load_state_dict(checkpoint[key]); heads[key].eval()
    baseline = {}
    for name in ['fixedComparisonTest', 'approvedReferenceDiagnostic']:
        index, subset_rows = sets[name]
        supported = [(i, r) for i, r in zip(index, subset_rows) if r['label'] in live['labels']]
        with torch.inference_mode():
            feats = old_net(torch.stack([image_tensor(Image.open(r['path'])) for _, r in supported]))
            p = (heads['head'](feats) / live['temperature']).softmax(1).numpy()
            fp = (heads['familyHead'](feats) / live['familyTemperature']).softmax(1).numpy()
            bp = (heads['brandHead'](feats) / live['brandTemperature']).softmax(1).numpy()
        policy_used = live['policy']
        baseline[name] = metrics(p, live['labels'], [r for _, r in supported], ocr_all, live['policy'],
                                 fp, live['families'], bp, live['brands'])
        baseline[name]['unsupportedSamples'] = len(subset_rows) - len(supported)

    # E-stage queue: every wrong, low-score, rejected or conflicting held-out prediction of the candidate.
    queue = []
    for name in ['fixedComparisonTest', 'approvedReferenceDiagnostic', 'newClassTest', 'holdout2']:
        result = candidate[name]
        if not result:
            continue
        for row, pred in zip(sets[name][1], result['predictions']):
            top1, score = pred['candidates'][0]['model'], pred['candidates'][0]['score']
            reasons = [k for k, hit in [('top1_wrong', top1 != row['label']), ('low_score', score < LOW_SCORE),
                                        ('not_accepted', not pred['accepted']),
                                        ('ocr_conflict', len(pred['ocrModels']) > 1 or (pred['ocrModels'] and pred['ocrModels'][0] != row['label']))] if hit]
            if reasons:
                queue.append({'set': name, 'image': row['relative'], 'path': row['path'], 'sha256': row['sha256'],
                              'label': row['label'], 'modelTop1': top1, 'top1Score': score,
                              'top5': pred['candidates'], 'accepted': pred['accepted'], 'ocrModels': pred['ocrModels'],
                              'reasons': reasons, 'claudeJudgement': None, 'claudeReason': None})

    torch.save({'backbone': net.state_dict(), 'head': head.state_dict(), 'familyHead': family_head.state_dict(),
                'brandHead': brand_head.state_dict()}, args.out / 'model.pt')
    summary = lambda r: None if r is None else {k: v for k, v in r.items() if k not in ('predictions', 'perClass')}
    report = {'version': datetime.now(timezone.utc).isoformat(), 'split': str(args.split), 'seed': SEED,
              'labels': labels, 'families': families, 'brands': brands, 'temperature': temperature,
              'familyTemperature': family_temperature, 'brandTemperature': brand_temperature, 'bestEpoch': best_epoch,
              'policy': policy, 'baselinePolicy': live['policy'], 'lowScoreThreshold': LOW_SCORE,
              'splits': {k: int(m.sum()) for k, m in masks.items()},
              'candidate': {k: summary(v) for k, v in candidate.items()},
              'baseline': {k: summary(v) for k, v in baseline.items()},
              'reviewQueueSize': len(queue), 'elapsedSeconds': round(time.monotonic() - started),
              'notes': ['Softmax scores are ranking scores, not probabilities of correctness.',
                        'holdout2 was pre-screened by the website model answering correctly; report separately, not a generalization test.',
                        'Live model in models/cpu-vision is unchanged; this run is a candidate only.']}
    save_json(args.out / 'metadata.json', {k: v for k, v in report.items() if k not in ('candidate', 'baseline')} |
              {'evaluation': report['candidate']})
    save_json(args.out / 'report.json', report)
    save_json(args.out / 'predictions.json', {'candidate': {k: v and v['predictions'] for k, v in candidate.items()},
                                              'candidatePerClass': {k: v and v['perClass'] for k, v in candidate.items()},
                                              'baseline': {k: v['predictions'] for k, v in baseline.items()}})
    save_json(args.out / 'review-queue.json', queue)
    print('Finished', json.dumps({'candidate': report['candidate'], 'baseline': report['baseline'],
                                  'queue': len(queue)}, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
