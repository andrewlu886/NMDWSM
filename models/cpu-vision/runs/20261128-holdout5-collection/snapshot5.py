import collect5 as c
import sys
prefix,out=sys.argv[1:3]
rows=[c.read(p) for p in sorted((c.RUN/'download-records').glob(prefix+'*.json'))]
if len(sys.argv)>3:rows=rows[:int(sys.argv[3])]
c.save(c.RUN/(out+'.json'),rows)
c.sheets(c.RUN/(out+'.json'),c.RUN/out)
print('snapshot rows',len(rows),'downloaded',sum(bool(r.get('cachePath')) for r in rows),flush=True)
