"""Finalize collection manifest and byte copies, never run a recognition model."""
import collect7 as c
from collections import Counter
import shutil, datetime

sourceaudit=c.read(c.RUN/'source-unit-audit-01.json')
for key in ['issues','identityHits','sourceOverCap','listingOverCap','unitOverCap']: assert not sourceaudit[key], key
assert sourceaudit['allNativeInspected']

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
c.save(c.RUN/'dedup-final-check-01.json',dedup)
assert not matches and not pairs, 'dedup failed: stop without copying'

print(c.json.dumps(dedup,ensure_ascii=False),flush=True)
