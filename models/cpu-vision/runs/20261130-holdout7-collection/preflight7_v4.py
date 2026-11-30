import collect7 as c
import sys
from collections import Counter

outname = sys.argv[1]
meta = {}
for pat in ['fetch-output-*.json', 'reconciled-*.json']:
    for f in sorted(c.RUN.glob(pat)):
        for r in c.read(f):
            if isinstance(r, dict) and r.get('cachePath'):
                meta[r['id']] = r
reviews = {}
for f in sorted(c.RUN.glob('human-review*.json')):
    for r in c.read(f):
        assert r['id'] not in reviews, ('duplicate review id', r['id'])
        reviews[r['id']] = r
for audit_file in sorted(c.RUN.glob('native-qa-[0-9][0-9].json')):
    for audit_row in c.read(audit_file)['rows']:
        ident = audit_row['id']
        if ident in reviews:
            prior = reviews[ident]
            reviews[ident] = {**prior, **audit_row, 'reading': {**prior.get('reading', {}), **audit_row.get('reading', {})}}
raw_review_count = len(reviews)
excluded = {}
for f in sorted(c.RUN.glob('human-dispositions-v*.json')):
    for r in c.read(f).get('excluded', []): excluded[r['id']] = r['reason']
borderline = [r['id'] for r in reviews.values() if r.get('reviewBorderline')]
reviews = {k:v for k,v in reviews.items() if k not in excluded and not v.get('reviewBorderline')}
gallery = {r['id']:r for r in c.read(c.RUN/'klein-gallery-ownership-audit.json')['validExistingMetadata']}
for r in c.read(c.RUN/'fetch-input-05v2.json'): gallery[r['id']] = r
data = []
for ident, review in reviews.items():
    r = meta[ident]
    if r.get('sourceDomain') == 'kleinanzeigen.de':
        assert ident in gallery, ('unverified listing gallery', ident)
        r = {**r, **gallery[ident]}
    h, thumb = c.fp(r['cachePath'])
    assert h['sha256'] == r['sha256']
    data.append(({**r, **review, **h}, thumb))
pairs = []
for i, (a, ta) in enumerate(data):
    for b, tb in data[i+1:]:
        dist = (int(a['dHash'], 16) ^ int(b['dHash'], 16)).bit_count()
        mae = float(c.np.abs(ta - tb).mean()) if dist <= 8 else None
        exact = a['sha256'] == b['sha256'] or a['pixelHash'] == b['pixelHash']
        if exact or (dist <= 8 and mae < 18):
            pairs.append({'a': a['id'], 'b': b['id'], 'exact': exact,
                          'dHashDistance': dist, 'rgb24Mae': mae})
rows = [r for r, t in data]
sources = Counter(r.get('sourceGroup', 'UNKNOWN') for r in rows)
listings = Counter(r['listingKey'] for r in rows)
labels = Counter(r['label'] for r in rows if r['evaluationBucket'] == 'main-core')
identitytext = (c.RUN/'documentary-identities.json').read_text(encoding='utf-8-sig').casefold()
identityhits = []
for r in rows:
    for field in ['serial', 'fpo']:
        value = r.get('reading', {}).get(field)
        if value and not any(ch in value for ch in '?*') and len(value) >= 7:
            if value.casefold() in identitytext:
                identityhits.append({'id': r['id'], 'field': field, 'value': value})
report = {
    'humanReviewedUniqueIds': len(rows),
    'rawHumanReviewedUniqueIds': raw_review_count,
    'excludedIds': list(excluded),
    'borderlineIds': borderline,
    'buckets': dict(Counter(r['evaluationBucket'] for r in rows)),
    'mainCoreCategories': dict(Counter(r['category'] for r in rows if r['evaluationBucket']=='main-core')),
    'sourceGroupOverCap': {k:v for k,v in sources.items() if v>2},
    'listingOverCap': {k:v for k,v in listings.items() if v>2},
    'mainLabelOverCap': {k:v for k,v in labels.items() if v>2},
    'referenceFingerprintHits': [{'id':r['id'], 'matches':r['dedup']['matches']} for r in rows if r['dedup']['matches']],
    'candidateFingerprintPairs': pairs,
    'documentaryIdentityTextHitsRequiringReview': identityhits,
    'frozen': False, 'eligibleForModelRun': False,
    'note': 'Preliminary audit only; all flagged source/unit/dedup cases require disposition before final selection.'
}
c.save(c.RUN/outname, report)
print(c.json.dumps(report, ensure_ascii=False), flush=True)
