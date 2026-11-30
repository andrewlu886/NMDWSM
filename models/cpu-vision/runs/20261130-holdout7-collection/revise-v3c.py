"""Human-review corrections only. Exclusive new artifacts, original-byte copies."""
import collect7 as c
import copy, re, hashlib, shutil, datetime
from collections import Counter

basepath=c.RUN/'selection-v2.json'
base=c.read(basepath)
base_sha=c.sha(basepath)
assert base_sha=='67f622f4edbf4113e7bcb1ef4e617c0b27caa1e398bb48593fed99660aa9688f'
outpath=c.RUN/'selection-v3.json'
assert not outpath.exists()
protected_paths={basepath,c.RUN/'selection.json',c.RUN/'claude-review.json',c.RUN/'copy-ledger.json'}
protected_paths.update(c.Path(r['path']) for r in base['items'])
before={str(p):c.sha(p) for p in protected_paths}
if (c.RUN/'v3-protected-before.json').exists():
    assert c.read(c.RUN/'v3-protected-before.json')==before
else:
    c.save(c.RUN/'v3-protected-before.json',before)
meta={}
for pat in ['fetch-output-*.json','reconciled-*.json']:
    for f in sorted(c.RUN.glob(pat)):
        for r in c.read(f):
            if isinstance(r,dict) and r.get('cachePath'):meta[r['id']]=r
new_specs=[
    dict(id='h7b09-054-i03',label='i5-13400',stratum='main',evaluationBucket='main-core',
         reading={'model':'i5-13400','sspec':'SRMBF','fpo':'L245F206T','serial':'M2N49J3303938'},
         note='Native-size physical retail box sticker reads full i5-13400, SRMBF, batch L245F206T and S/N M2N49J3303938. Previously manually read on sheet-09b-02; native-size reread for v3. No overlay, mask or watermark observed.'),
    dict(id='h7b08-040-i02',label='R9-5950X',stratum='unsupportedCpu',evaluationBucket='challenge-unsupportedCpu',
         reading={'model':'R9-5950X','serialCandidate':'9JM5612P10035','serialPrefixCandidate':'9JM5612'},
         identityTextUncertain=True,
         note='Native-size physical box label reads AMD Ryzen 9 5950X. Box rests at an oblique angle on bubble wrap over wood; same-listing gallery shows other sides in the same environment. Looks like a physical product photograph, not a render. Tiny serial transcription is uncertain; independent physical identity and original photographer are not certified.')]
refs=c.read(c.RUN/'reference-fingerprints-v2.json')
rt=c.np.load(c.RUN/'reference-thumbs-v2.npz')['thumbs'].astype(c.np.int16)
assert len(refs)==len(rt)
unresolved=[r['path'] for r in refs if not c.Path(r['path']).is_file()]
assert not unresolved
rd=c.np.array([int(r['dHash'],16) for r in refs],dtype=c.np.uint64)
lookup=c.np.array([i.bit_count() for i in range(256)],dtype=c.np.uint8)
refsha={r['sha256'] for r in refs};refpixels={r['pixelHash'] for r in refs}
oldtext=(c.RUN/'documentary-identities.json').read_text('utf-8-sig').casefold()
usedsources=set(c.read(c.RUN/'used-source-keys.json'));usedgroups=set(c.read(c.RUN/'used-source-groups.json'))
newrows=[];checks=[]
labels=set(c.read(c.REPO/'models/cpu-vision/metadata.json')['labels'])
for spec in new_specs:
    r=copy.deepcopy(meta[spec['id']]);r.update(spec)
    h,thumb=c.fp(r['cachePath']);assert h['sha256']==r['sha256'];r.update(h)
    raw=c.Path(r['pagePath']).read_bytes();assert hashlib.sha256(raw).hexdigest()==r['pageSha256']
    text=c.normalize(raw.decode('utf-8',errors='replace'))
    assert c.urlsplit(r['imageUrl']).path in text
    first=re.search(r'https://img\.fril\.jp/img/(\d+)/l/',text)
    product=re.search(r'/img/(\d+)/l/',r['imageUrl'])
    assert first and product and first[1]==product[1]
    owner=re.search(r'https://fril\.jp/shop/[^"<>\s\\/]+',text);assert owner
    ownerhash=hashlib.sha256(owner[0].encode()).hexdigest()
    assert r['sourceGroup']=='fril.jp:public-owner:'+ownerhash[:16]
    assert c.key(r['sourceUrl']) not in usedsources
    assert r['sourceGroup'] not in usedgroups
    r.update(publicOwnerHash=ownerhash,sourceGroup='fril.jp:public-owner:'+ownerhash[:16],ownerUnresolved=False)
    assert c.key(r['sourceUrl']) not in usedsources and r['sourceGroup'] not in usedgroups
    exact=h['sha256'] in refsha or h['pixelHash'] in refpixels
    distances=lookup[c.np.bitwise_xor(rd,c.np.uint64(int(h['dHash'],16))).view(c.np.uint8).reshape(-1,8)].sum(axis=1)
    matches=[]
    for k in c.np.flatnonzero(distances<=8):
        mae=float(c.np.abs(rt[k]-thumb).mean())
        if mae<18:matches.append({'reference':refs[int(k)]['path'],'dHashDistance':int(distances[k]),'rgb24Mae':mae})
    assert not exact and not matches
    values=[v for k,v in r['reading'].items() if k in ['fpo','serial','serialCandidate','serialPrefixCandidate']]
    if r['id']=='h7b09-054-i03':values.append('L245F206')
    identityhits=[v for v in values if v and len(v)>=7 and v.casefold() in oldtext]
    assert not identityhits,(r['id'],identityhits)
    assert (r['label'] in labels)==(r['stratum']=='main')
    r.update(category='盒裝',legibility='legible',visualLabel=r['label'],humanReviewed=True,nativeInspected=True,
             reviewBorderline=False,humanReviewMethod='Manual contact sheet and native-size visual reread; no recognition tools.',
             humanReviewRecord=str(c.RUN/'v3-new-image-checks.json'),sourceRelation='newSource',sourceKey=c.key(r['sourceUrl']),
             origin='holdout7-existing-unselected-pool',sourceOriginalPhotographerVerified=False,independentUnitVerified=False,
             sourceIndependenceStatus='No recorded fingerprint/listing/complete available identity match. Uncertain identity text cannot prove physical independence.',
             unitGroup='h7:unit:'+r['id'],group='h7:unit:'+r['id'],photoGroup='h7:photo:'+r['pixelHash'][:20],
             sharedUnitWithMain=False,frozen=False,eligibleForModelRun=False,recognitionExecuted=False,trainingExecuted=False,
             status='pending-Claude-review',claudeReviewStatus='pending',evaluationBucketInherited=r['evaluationBucket'])
    newrows.append(r)
    checks.append({'id':r['id'],'label':r['label'],'sha256':r['sha256'],'sourceUrl':r['sourceUrl'],
                   'sourceGroup':r['sourceGroup'],'pagePath':r['pagePath'],'pageSha256':r['pageSha256'],
                   'imageInPrimaryListingGallery':True,'sourceGroupSeenInReferencePools':False,'listingSeenInReferencePools':False,
                   'referencesCompared':len(refs),'unresolvedReferencePaths':0,'exactMatches':0,'nearMatches':matches,
                   'oldDocumentaryIdentityMatches':identityhits,'identityReading':r['reading'],'nativeInspected':True,
                   'sourcePhotographerVerified':False,'independentUnitVerified':False,'manualNote':r['note']})

rows=[];moved='h7b07-132-i01';removed='h7b01-059-i01'
for old in base['items']:
    if old['id']==removed:continue
    row=copy.deepcopy(old)
    if row['id']==moved:
        row.update(evaluationBucket='main-borderline',evaluationBucketInherited='main-borderline',reviewBorderline=True,
                   reviewBorderlineReason='Claude #307: K suffix mostly obscured by glare at native resolution; complete suffix is not robustly visible.',
                   legibility='notLegible',visualLabel=None,claudeReviewStatus='borderline',claudeReviewRecord=str(c.RUN/'claude-review.json'))
        row['reading']={**row.get('reading',{}),'model':None,'partialModel':'i7-13700[tail obscured by glare]','contextualModelCandidate':'i7-13700K'}
    rows.append(row)
rows.extend(newrows)
assert len(rows)==194
core=[r for r in rows if r['evaluationBucket']=='main-core']
assert len(core)==100 and Counter(r['category'] for r in core)=={'散片':50,'盒裝':50}
for field in ['sourceGroup','sourceKey','unitGroup']:
    assert max(Counter(r[field] for r in rows).values())<=2,field
assert max(Counter(r['label'] for r in core).values())<=2
for new in newrows:
    for old in rows:
        if old['id']==new['id']:continue
        for field in ['fpo','serial']:
            value=new['reading'].get(field)
            if value:assert value not in [old.get('reading',{}).get(field),old.get('identityContextReading',{}).get(field)]
pairhits=[]
for new in newrows:
    _,tn=c.fp(new['cachePath'])
    for other in rows:
        if other['id']==new['id']:continue
        d=(int(new['dHash'],16)^int(other['dHash'],16)).bit_count()
        exact=new['sha256']==other['sha256'] or new['pixelHash']==other['pixelHash']
        mae=None
        if d<=8:
            _,to=c.fp(other['cachePath']);mae=float(c.np.abs(tn-to).mean())
        if exact or (d<=8 and mae<18):pairhits.append({'a':new['id'],'b':other['id'],'dHashDistance':d,'rgb24Mae':mae})
assert not pairhits
for r in newrows:
    dest=c.DEST/r['label']/r['category']/(r['id']+'_'+r['sha256'][:10]+c.Path(r['cachePath']).suffix)
    assert not dest.exists(),str(dest)
    r['path']=str(dest)
c.save(c.RUN/'v3-new-image-checks.json',{'newImages':checks,'mutualSelectionFingerprintMatches':pairhits,
    'maxPerSourceGroup':2,'maxPerUnitGroup':2,'maxPerModelMainCore':2,'frozen':False,'eligibleForModelRun':False})
receipts=[]
for r in newrows:
    dest=c.Path(r['path']);dest.parent.mkdir(parents=True,exist_ok=True)
    with c.Path(r['cachePath']).open('rb') as src,dest.open('xb') as dst:shutil.copyfileobj(src,dst)
    assert c.sha(dest)==r['sha256']
    receipts.append({'id':r['id'],'path':str(dest),'source':r['cachePath'],'sha256':r['sha256'],'reencoded':False})
c.save(c.RUN/'v3-copy-ledger.json',receipts)
def stats_for(a):
    return dict(images=len(a),unitGroups=len({r['unitGroup'] for r in a}),sourceGroups=len({r['sourceGroup'] for r in a}),
                byCategory=dict(Counter(r['category'] for r in a)),byLabel=dict(sorted(Counter(r['label'] for r in a).items())),
                bySourceDomain=dict(Counter(r['sourceDomain'] for r in a)))
challenge=[r for r in rows if r['stratum']!='main'];borderline=[r for r in rows if r.get('reviewBorderline')]
stats={**base['stats'],'selected':len(rows),'mainCore':stats_for(core),'challenge':stats_for(challenge),'borderline':stats_for(borderline),
       'buckets':dict(Counter(r['evaluationBucket'] for r in rows)),'allUnitGroups':len({r['unitGroup'] for r in rows}),
       'mainLabels':len({r['label'] for r in core}),'sharedChallengeImagesWithMain':sum(r['sharedUnitWithMain'] for r in challenge)}
diff={'basePath':str(basepath),'baseSha256':base_sha,'moved':[{'id':moved,'from':'main-core','to':'main-borderline','reason':'K suffix obscured by glare; visual reading marked incomplete.'}],
      'removed':[{'id':removed,'label':'Threadripper 1950X','reason':'Seller-authored photograph cannot be established from saved source page. Stock/render concern unresolved; replace conservatively. Original photo and v2 retained.'}],
      'added':[{'id':r['id'],'label':r['label'],'evaluationBucket':r['evaluationBucket'],'path':r['path'],'sha256':r['sha256'],'sourceUrl':r['sourceUrl']} for r in newrows],
      'fieldChanges':[],'unchangedRetainedRows':0,'frozen':False,'eligibleForModelRun':False}
byid={r['id']:r for r in rows}
for old in base['items']:
    if old['id'] not in byid:continue
    new=byid[old['id']];fields={k:{'before':old.get(k),'after':new.get(k)} for k in set(old)|set(new) if old.get(k)!=new.get(k)}
    if fields:diff['fieldChanges'].append({'id':old['id'],'fields':fields})
    else:diff['unchangedRetainedRows']+=1
assert diff['unchangedRetainedRows']==191 and len(diff['fieldChanges'])==1
c.save(c.RUN/'selection-v2-to-v3-diff.json',diff)
selection={**copy.deepcopy(base),'version':3,'status':'pending-Claude-review','items':rows,'stats':stats,
           'supersedes':str(basepath),'supersedesSha256':base_sha,'selectionDiffRecord':str(c.RUN/'selection-v2-to-v3-diff.json'),
           'claudeReviewRecord':str(c.RUN/'claude-review.json'),'frozen':False,'eligibleForModelRun':False,
           'revisionCreatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
c.save(outpath,selection)
c.save(c.RUN/'stats-v3.json',stats)
after={path:c.sha(path) for path in before}
changes=[path for path in before if before[path]!=after[path]]
assert not changes
c.save(c.RUN/'v3-protected-diff.json',{'checkedExistingFiles':len(before),'changedFiles':changes,'changedOrMissingCount':0,
    'scope':'All 193 v2 photos plus selection v1/v2, Claude review and original copy ledger. No old image or old manifest modified; all new writes exclusive.',
    'priorFullInventoryReport':str(c.RUN/'protected-diff.json'),'priorExpectedExternalChangesConfirmedByClaude':'#307 confirms old step4 latency.json and latency2.log were his measurement writes.'})
print(c.json.dumps({'path':str(outpath),'sha256':c.sha(outpath),'stats':stats,'added':diff['added'],'unchangedRetainedRows':191},ensure_ascii=False),flush=True)
