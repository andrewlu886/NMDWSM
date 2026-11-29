"""Read-only fingerprint helpers matching Codex's original CPU photo audit."""
from pathlib import Path
import hashlib
import json
import numpy as np
from PIL import Image, ImageOps

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def fingerprint(path):
    path = Path(path)
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw).convert('RGB')
        gray = np.asarray(im.resize((9, 8)).convert('L'))
        dhash = sum(int(bit) << i for i, bit in enumerate((gray[:, 1:] > gray[:, :-1]).flatten()))
        return {'path': str(path), 'sha256': sha(path),
                'pixelHash': hashlib.sha256(im.tobytes() + str(im.size).encode()).hexdigest(),
                'dhash': str(dhash), 'dhashHex': format(dhash, '016x'),
                'width': im.width, 'height': im.height}, np.asarray(im.resize((24, 24)), dtype=np.uint8)

def compare(candidate, references):
    h, thumb = candidate
    checked = []
    for other, other_thumb in references:
        distance = (int(h['dhash']) ^ int(other['dhash'])).bit_count()
        same_sha = h['sha256'] == other['sha256']
        same_pixels = h['pixelHash'] == other['pixelHash']
        mae = float(np.abs(thumb.astype(np.int16) - other_thumb.astype(np.int16)).mean()) if distance <= 8 else None
        checked.append({'path': other['path'], 'shaMatch': same_sha, 'pixelMatch': same_pixels,
                        'dhashDistance': distance, 'mae24': mae,
                        'matchesThreshold': same_sha or same_pixels or (distance <= 8 and mae < 18)})
    return checked

def load_baseline(out, repo, data):
    baseline = read(out / 'baseline-fingerprints.json')
    actual = {str(p.resolve()).lower() for p in data.rglob('*') if p.is_file()
              and p.suffix.lower() in {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}
              and not p.relative_to(data).parts[0].startswith('_')}
    assert len(baseline) == 1502 and actual == {str(Path(r['path']).resolve()).lower() for r in baseline}
    assert all(sha(r['path']) == r['sha256'] for r in baseline)
    cache = repo / '.cache/cpu-topup2-20261122'
    cached_rows = read(cache / 'baseline.json')
    with np.load(cache / 'baseline-fingerprints.npz', allow_pickle=False) as archive:
        thumbs = archive['thumbs']
    assert thumbs.shape == (1486, 24, 24, 3)
    lookup = {r['sha256']: (r, thumbs[i]) for i, r in enumerate(cached_rows)}
    refs = []
    reused = 0
    for r in baseline:
        if r['sha256'] in lookup:
            old, thumb = lookup[r['sha256']]
            assert old['pixelHash'] == r['pixelHash'] and str(old['dhash']) == str(r['dhash'])
            refs.append((r, thumb))
            reused += 1
        else:
            h, thumb = fingerprint(r['path'])
            assert all(h[k] == r[k] for k in ('sha256', 'pixelHash', 'dhash'))
            refs.append((h, thumb))
    return refs, {'baselineCount': len(baseline), 'sourceShaVerified': len(baseline),
                  'cachedThumbnailsReusedWithMatchingFingerprints': reused,
                  'remainingImagesFreshlyDecoded': len(baseline) - reused,
                  'cacheNpzSha256': sha(cache / 'baseline-fingerprints.npz')}
