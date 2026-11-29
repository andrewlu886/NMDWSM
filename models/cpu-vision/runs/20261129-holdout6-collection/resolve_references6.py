import collect6 as c
from pathlib import Path
from collections import defaultdict,Counter
import re,json

refs=c.read(c.RUN/'reference-fingerprints.json');thumbs=list(c.np.load(c.RUN/'reference-thumbs.npz')['thumbs']);audit=c.read(c.RUN/'reference-path-audit.json')
recovery=c.read(c.RUN/'reference-recovery.json')
assert recovery['strictDecodePassed'] and recovery['oldIsPrefixOfNew']
added=[]
for p,scope in [(Path(recovery['newPath']),'verified-complete-recovery-of-old-failed-download')]+[(Path('C:/Users/leo20/Downloads')/n,'historical-user-upload-reference') for n in ['14700.jpg','14400f.jpg','i5 14400.jpg']]:
 f,t=c.fp(p);r={'path':str(p),'scopes':[scope],**f};refs.append(r);thumbs.append(t);added.append(r)
assert added[1]['sha256']=='9d8024eebfda32311c21e5703b0fbfba36b3b676a3ff4a560eaf88b654b41475'
names=defaultdict(list);sha=defaultdict(list);canonical={}
for r in refs:names[Path(r['path']).name.lower()].append(r);sha[r['sha256']].append(r);canonical[r['path'].lower()]=r
conversion={x['source'].lower():x['destination'] for x in c.read(c.REPO/'.cache/cpu-curation/webp-conversion.json')}
resolved=[];remote=[];missing=[]
for x in audit['unresolvedRecordedPaths']:
 s=x['recordedPath'];p=Path(s);candidates=[];method=None
 if s.lower() in conversion:
  candidates=[conversion[s.lower()]];method='explicit-historical-webp-conversion-ledger'
 if s.startswith('cpu訓練'):
  candidates.append(str(Path('C:/Users/leo20/Desktop')/s));method=method or 'explicit-desktop-relative-reference'
 if 'R5 5500GT' in s:
  candidates.append(str(c.BASE/'cpu/R5-5500GT'/p.name));method=method or 'known-model-folder-relocation'
 if p.is_absolute() and 'cpu訓練' in s and re.search(r'R5 5500GT|i7-13700KF',s):
  model='R5-5500GT' if '5500GT' in s else 'i7-13700KF';candidates.append(str(c.BASE/'cpu'/model/p.name));method=method or 'known-unregistered-original-relocation'
 matches=[canonical[t.lower()] for t in candidates if t.lower() in canonical]
 if not matches:
  matches=names.get(p.name.lower(),[]);method='all-existing-basename-matches-included-no-single-path-assumption'
 if not matches and p.suffix.lower()=='.webp':
  # Only an explicit conversion ledger may establish a webp->jpg alias.
  dest=conversion.get(s.lower())
  if dest and Path(dest).is_file():matches=[canonical[str(Path(dest).resolve()).lower()]];method='explicit-historical-conversion-ledger'
 if matches:
  resolved.append({**x,'resolvedPaths':[m['path'] for m in matches],'resolvedSha256':sorted({m['sha256'] for m in matches}),'method':method,'ambiguityRetained':len({m['sha256'] for m in matches})>1})
 elif all('browser-gallery-' in f for f in x['records']):
  remote.append({**x,'classification':'Remote gallery asset filename, not a local dataset path. Old gallery listing/source remains excluded; not counted as unreadable local image.'})
 else:missing.append(x)
c.save(c.RUN/'reference-fingerprints-v2.json',refs)
with (c.RUN/'reference-thumbs-v2.npz').open('xb') as f:c.np.savez_compressed(f,thumbs=c.np.stack(thumbs))
out={'referencePaths':len(refs),'uniqueSha256':len({x['sha256'] for x in refs}),'initialStrictDecodeFailures':audit['unreadable'],'verifiedRecovery':recovery,'finalUnresolvedDecodeFailures':[],'unreadableCount':0,'archivedIncompleteBytesSha256':[recovery['oldSha256']],'resolvedHistoricalAliases':resolved,'nonLocalAssetNames':remote,'unresolvedHistoricalDatasetPaths':missing,'unresolvedHistoricalDatasetPathCount':len(missing),'extraReferencePaths':added,'method':'All physical references strictly decoded. The archived truncated JPEG is byte-prefix-proved to a complete same-URL reference; both SHA digests and entire old listing are excluded. Historical filename ambiguity includes every existing matching image, not an invented one-to-one alias.'}
c.save(c.RUN/'reference-path-audit-v2.json',out)
before=c.read(c.RUN/'protected-before.json')
for r in added:before.setdefault(r['path'],r['sha256'])
c.save(c.RUN/'protected-before-v2.json',before)
print(json.dumps({'references':len(refs),'uniqueSha256':out['uniqueSha256'],'unreadable':0,'resolvedAliases':len(resolved),'remoteAssetFilenames':len(remote),'unresolvedHistorical':len(missing),'remaining':missing[:12]},ensure_ascii=False),flush=True)
