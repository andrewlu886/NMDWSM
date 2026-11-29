import collect5 as c
import sys
taken=set()
for p in c.RUN.glob('snapshot-*.json'):
 data=c.read(p)
 if isinstance(data,list):taken.update(r['id'] for r in data)
rows=[c.read(p) for p in sorted((c.RUN/'download-records').glob('*.json'))]
rows=[r for r in rows if r['id'] not in taken and r.get('cachePath')][:int(sys.argv[2])]
c.save(c.RUN/(sys.argv[1]+'.json'),rows);c.sheets(c.RUN/(sys.argv[1]+'.json'),c.RUN/sys.argv[1]);print('new original photos',len(rows),flush=True)
