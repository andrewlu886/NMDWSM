"""Finalize collection manifest and byte copies, never run a recognition model."""
import collect7 as c
from collections import Counter
import shutil, datetime

sourceaudit=c.read(c.RUN/'source-unit-audit-01.json')
for key in ['issues','identityHits','sourceOverCap','listingOverCap','unitOverCap']: assert not sourceaudit[key], key
assert sourceaudit['allNativeInspected']
protected = c.read(c.RUN/'protected-diff.json')
audit=c.read(c.RUN/'reference-path-audit-v2.json')
assert audit['unreadableCount']==0 and audit['unresolvedHistoricalDatasetPathCount']==0
rows=c.read(c.RUN/'selection-draft-01.json')['items']
refs=c.read(c.RUN/'reference-fingerprints-v2.json')
refthumbs=c.np.load(c.RUN/'reference-thumbs-v2.npz')['thumbs'].astype(c.np.int16)
assert len(refs)==len(refthumbs)
dh=c.np.array([int(r['dHash'],16) for r in refs],dtype=c.np.uint64)
lookup=c.np.array([i.bit_count() for i in range(256)],dtype=c.np.uint8)
refsha={r['sha256'] for r in refs};refpixels={r['pixelHash'] for r in refs}
fingerprints=[];thumbs=[];matches=[]
for row in rows:
    fp,thumb=c.fp(row['cachePath']);assert fp['sha256']==row['sha256'];row.update(fp)
    if fp['sha256'] in refsha or fp['pixelHash'] in refpixels:matches.append({'id':row['id'],'type':'exact'})
    distances=lookup[c.np.bitwise_xor(dh,c.np.uint64(int(fp['dHash'],16))).view(c.np.uint8).reshape(-1,8)].sum(axis=1)
    for index in c.np.flatnonzero(distances<=8):
        mae=float(c.np.abs(refthumbs[index]-thumb).mean())
        if mae<18:matches.append({'id':row['id'],'reference':refs[int(index)]['path'],'dHashDistance':int(distances[index]),'rgb24Mae':mae})
    fingerprints.append(fp);thumbs.append(thumb)
pairs=[]
for i,a in enumerate(rows):
    for j in range(i+1,len(rows)):
        b=rows[j];distance=(int(a['dHash'],16)^int(b['dHash'],16)).bit_count()
        exact=a['sha256']==b['sha256'] or a['pixelHash']==b['pixelHash']
        mae=float(c.np.abs(thumbs[i]-thumbs[j]).mean()) if distance<=8 else None
        if exact or (distance<=8 and mae<18):pairs.append({'a':a['id'],'b':b['id'],'exact':exact,'dHashDistance':distance,'rgb24Mae':mae})
dedup={'referencePaths':len(refs),'referenceUniqueSha256':len(refsha),'selectedIncludingBorderline':len(rows),
       'referenceMatches':matches,'candidatePairs':pairs,'unresolvedReferencePaths':0,'unreadableReferences':0,
       'criteria':'SHA256 OR EXIF-transposed RGB pixel hash OR (dHash<=8 AND RGB24 MAE<18)',
       'sourceUnitAudit':str(c.RUN/'source-unit-audit-01.json'),
       'limitations':['No fingerprint algorithm proves physical independence when identity is unreadable or undocumented.','Cross-platform reposts without readable identity remain possible; Claude must independently check photographic environments.'],
       'frozen':False,'eligibleForModelRun':False}
c.save(c.RUN/'dedup-audit.json',dedup)
assert not matches and not pairs, 'dedup failed: stop without copying'
targets=[]
for row in rows:
    category=row.get('category') or 'nonCpu';label=row.get('label') or 'nonCpu'
    if row['stratum']=='nonCpu':category='nonCpu';label='nonCpu'
    dest=c.DEST/label/category/(row['id']+'_'+row['sha256'][:10]+c.Path(row['cachePath']).suffix)
    assert not dest.exists(), ('target collision',str(dest))
    targets.append(dest)
receipts=[]
for row,dest in zip(rows,targets):
    dest.parent.mkdir(parents=True,exist_ok=True)
    with c.Path(row['cachePath']).open('rb') as src,dest.open('xb') as out:shutil.copyfileobj(src,out)
    assert c.sha(dest)==row['sha256']
    receipts.append({'id':row['id'],'source':row['cachePath'],'path':str(dest),'sha256':row['sha256'],'reencoded':False})
    row['path']=str(dest)
    row['humanReviewMethod']='Manual contact sheet followed by independent native-size visual inspection; no OCR, classifier or Gemma.'
    row['status']='pending-Claude-review'
    row['sourceNoveltyScope']='New public listings outside all inventoried prior pools; no physical-independence guarantee for unreadable identities.'
c.save(c.RUN/'copy-ledger.json',receipts)
def stats_for(a):
    return dict(images=len(a),unitGroups=len({r['unitGroup'] for r in a}),sourceGroups=len({r['sourceGroup'] for r in a}),
                byCategory=dict(Counter(r.get('category','nonCpu') for r in a)),byLabel=dict(sorted(Counter(r.get('label') or 'nonCpu' for r in a).items())),
                bySourceDomain=dict(Counter(r['sourceDomain'] for r in a)))
core=[r for r in rows if r['evaluationBucket']=='main-core'];challenge=[r for r in rows if r['stratum']!='main'];borderline=[r for r in rows if r.get('reviewBorderline')]
stats={'selected':len(rows),'mainCore':stats_for(core),'challenge':stats_for(challenge),'borderline':stats_for(borderline),
       'buckets':dict(Counter(r['evaluationBucket'] for r in rows)),'allUnitGroups':len({r['unitGroup'] for r in rows}),
       'sharedChallengeImagesWithMain':sum(r['sharedUnitWithMain'] for r in challenge),
       'mainLabels':len({r['label'] for r in core}), 'initialScreeningUniqueIds':190,'initialScreeningPercent':100,
       'maximumSourceGroupImages':max(Counter(r['sourceGroup'] for r in rows).values())}
selection={'version':1,'status':'pending-Claude-review','protocolPath':str(c.RUN/'protocol.json'),'seed':2026113007,
           'stats':stats,'items':rows,'frozen':False,'eligibleForModelRun':False,'recognitionExecuted':False,'trainingExecuted':False,
           'scoringPolicy':{'core':'Report core main separately; do not use borderline to replace a failed core photo after evaluation.','borderline':'Report separately, excluded from core denominator.','challenge':'Report nonCpu/notLegibleSupportedCpu/unsupportedCpu separately; also report unit-level results and shared-with-main subset.'},
           'limitations':dedup['limitations']+['Challenge contains many CPU underside views; this does not represent only blurred top markings.','Sources span four marketplaces; geographic and platform concentration remain.','Main uses complete human-legible SKU eligibility and category/model caps; no claim of a population-random probability sample.'],
           'protectedDiffPath':str(c.RUN/'protected-diff.json'), 'protectedChangedOrMissingCount':protected['changedOrMissingCount'], 'createdAt':datetime.datetime.now(datetime.timezone.utc).isoformat()}
c.save(c.RUN/'selection.json',selection)
c.save(c.RUN/'stats.json',stats)
dispositions=[r for f in sorted(c.RUN.glob('human-dispositions-v*.json')) for r in c.read(f).get('excluded',[])]
c.save(c.RUN/'rejected.json',{'items':dispositions,'additionalContactSheetDecisions':[str(f) for f in sorted(c.RUN.glob('human-contact-audit-*.json'))],
                            'note':'Downloaded but unreviewed or unselected pool files are not asserted eligible. All original files retained.'})
labels=c.read(c.REPO/'models/cpu-vision/metadata.json')['labels']
c.save(c.RUN/'missing-by-label.json',{'notRepresentedInMain':[x for x in labels if x not in {r['label'] for r in core}],
                                  'note':'Main total/category quotas fulfilled. Not every one of 114 labels can be represented in 100 images.'})
print(c.json.dumps({'selectionPath':str(c.RUN/'selection.json'),'sha256':c.sha(c.RUN/'selection.json'),'stats':stats},ensure_ascii=False),flush=True)
