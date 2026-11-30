"""Read-only photo/source audit; new exclusive reports only, no inference."""
import collect7 as c
import sys, re, hashlib
from collections import Counter, defaultdict

tag = sys.argv[1]
meta = {}
for pat in ['fetch-output-*.json', 'reconciled-*.json']:
    for f in sorted(c.RUN.glob(pat)):
        for row in c.read(f):
            if isinstance(row, dict) and row.get('cachePath'): meta[row['id']] = row
reviews = {}
for f in sorted(c.RUN.glob('human-review*.json')):
    for row in c.read(f):
        assert row['id'] not in reviews
        reviews[row['id']] = {**row, 'humanReviewRecord': str(f)}
for f in sorted(c.RUN.glob('native-qa-[0-9][0-9].json')):
    for row in c.read(f)['rows']:
        old = reviews[row['id']]
        reviews[row['id']] = {**old, **row, 'reading': {**old.get('reading', {}), **row.get('reading', {})}}
excluded = {r['id']:r['reason'] for f in sorted(c.RUN.glob('human-dispositions-v*.json')) for r in c.read(f).get('excluded', [])}
gallery = {r['id']:r for r in c.read(c.RUN/'klein-gallery-ownership-audit.json')['validExistingMetadata']}
gallery.update({r['id']:r for r in c.read(c.RUN/'fetch-input-05v2.json')})
def canonical(u):
    value = str(u or '')
    if 'kleinanzeigen' in value:
        match = re.search(r'/(\d{8,})(?:-\d+-\d+)?/?$', value)
        if match: return 'kleinanzeigen/listing/'+match[1]
    if 'willhaben' in value:
        match = re.search(r'(\d{8,})/?$', value)
        if match: return 'willhaben/listing/'+match[1]
    return c.key(value) if value.startswith('http') else value
used = {canonical(x) for x in c.read(c.RUN/'used-source-keys.json')}
oldgroups = set(c.read(c.RUN/'used-source-groups.json'))
oldtext = (c.RUN/'documentary-identities.json').read_text('utf-8-sig').casefold()
rows, issues, pageaudit, identityhits = [], [], [], []
for ident, review in reviews.items():
    if ident in excluded: continue
    row = {**meta[ident], **review}
    if row['sourceDomain']=='kleinanzeigen.de':
        assert ident in gallery
        row.update(gallery[ident]); row.update(review)
    page = c.Path(row['pagePath']); raw = page.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['pageSha256'], ident
    text = c.normalize(raw.decode('utf-8', errors='replace'))
    imagepath = c.urlsplit(row['imageUrl']).path
    present = imagepath in text
    if row['sourceDomain']=='fril.jp':
        owner = re.search(r'https://fril\.jp/shop/[^"<>\s\\/]+', text)
        if owner:
            oh = hashlib.sha256(owner[0].encode()).hexdigest()
            row.update(sourceGroup='fril.jp:public-owner:'+oh[:16], publicOwnerHash=oh, ownerUnresolved=False)
        else: issues.append({'id':ident,'type':'unresolved-owner'})
        product = re.search(r'/img/(\d+)/l/', imagepath)
        first = re.search(r'https://img\.fril\.jp/img/(\d+)/l/', text)
        if not product or not first or product[1]!=first[1]: issues.append({'id':ident,'type':'not-primary-product-gallery'})
    if not present: issues.append({'id':ident,'type':'image-url-not-in-page'})
    if canonical(row['sourceUrl']) in used: issues.append({'id':ident,'type':'old-listing'})
    if row.get('sourceGroup') in oldgroups: issues.append({'id':ident,'type':'old-source-group'})
    pageaudit.append({'id':ident,'pageSha256':row['pageSha256'],'imagePathPresent':present,'sourceGroup':row.get('sourceGroup')})
    for fieldset in ['reading', 'identityContextReading']:
        for field in ['serial','fpo']:
            value = row.get(fieldset,{}).get(field)
            if value and len(value)>=7 and not any(x in value for x in '?*') and value.casefold() in oldtext:
                identityhits.append({'id':ident,'field':fieldset+'.'+field,'value':value})
    assert row.get('nativeInspected'), ident
    row.update(visualLabel=row.get('reading',{}).get('model') if row.get('legibility')=='legible' else None,
               sourceKey=canonical(row['sourceUrl']), sourceRelation='newSource', origin='fresh-public-listing',
               independentUnitVerified=False, sourceOriginalPhotographerVerified=False,
               sourceIndependenceStatus='No old recorded identity/listing/fingerprint match; undocumented or unreadable identities do not prove physical independence.',
               frozen=False, eligibleForModelRun=False, recognitionExecuted=False, trainingExecuted=False,
               claudeReviewStatus='pending', path=row['cachePath'])
    if row.get('reviewBorderline'): row['evaluationBucket']='main-borderline'
    rows.append(row)

# Conservative same-listing grouping across main and challenge, plus explicit links.
parent = {r['id']:r['id'] for r in rows}
def find(x):
    while parent[x]!=x:
        parent[x]=parent[parent[x]];x=parent[x]
    return x
def union(a,b):
    a,b=find(a),find(b)
    if a!=b: parent[max(a,b)] = min(a,b)
bylisting, identities = {}, {}
for row in rows:
    ident=row['id']; key=row['sourceKey']
    if key in bylisting: union(ident,bylisting[key])
    else: bylisting[key]=ident
    for field in ['serial','fpo']:
        value=row.get('reading',{}).get(field) or row.get('identityContextReading',{}).get(field)
        if value and len(value)>=7 and not any(x in value for x in '?*'):
            k=(row.get('label'),field,value)
            if k in identities: union(ident,identities[k])
            else: identities[k]=ident
    other=row.get('sameUnitAs')
    if other in parent: union(ident,other)
mainunits={find(r['id']) for r in rows if r['evaluationBucket']=='main-core'}
for row in rows:
    row['unitGroup']='h7:unit:'+find(row['id'])
    row['group']=row['unitGroup']
    row['sharedUnitWithMain']=row['evaluationBucket']!='main-core' and find(row['id']) in mainunits
    row['photoGroup']='h7:photo:'+row['pixelHash'][:20]
    row['evaluationBucketInherited']=row['evaluationBucket']
    if row['stratum']!='main': row['evaluationBucket']='challenge-'+row['stratum']
def caps(field): return {k:v for k,v in Counter(r[field] for r in rows).items() if v>2}
report={'pageAudit':pageaudit,'issues':issues,'identityHits':identityhits,
        'sourceOverCap':caps('sourceGroup'),'listingOverCap':caps('sourceKey'),'unitOverCap':caps('unitGroup'),
        'allNativeInspected':all(r.get('nativeInspected') for r in rows),
        'allImages':len(rows),'coreImages':sum(not r.get('reviewBorderline') for r in rows),
        'sourceDomains':dict(Counter(r['sourceDomain'] for r in rows)),
        'sharedChallengeImagesWithMain':sum(r['sharedUnitWithMain'] for r in rows),
        'frozen':False,'eligibleForModelRun':False}
c.save(c.RUN/('source-unit-audit-'+tag+'.json'),report)
c.save(c.RUN/('selection-draft-'+tag+'.json'),{'items':rows,'frozen':False,'eligibleForModelRun':False,'status':'pending-final-audit'})
print(c.json.dumps({k:v for k,v in report.items() if k!='pageAudit'},ensure_ascii=False),flush=True)
