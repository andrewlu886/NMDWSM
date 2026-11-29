import collect6 as c
import random,re,sys
batch=sys.argv[1] if len(sys.argv)>1 else '04'
rng=random.Random(2026112906+4);used=set(c.read(c.RUN/'used-source-keys.json'))
for f in c.RUN.glob('pages-input-*.json'):
 for x in c.read(f):used.add(c.key(x['sourceUrl']))
rows=[]
for f in sorted((c.RUN/'catalog-records').glob('*.json')):
 p=c.read(f)
 if '/s-pc-zubehoer-software/' not in p.get('sourceUrl',''):continue
 a=list(p.get('items',[]));rng.shuffle(a);n=0
 for x in a:
  u=x['sourceUrl'];t=x.get('titleHint','');k=c.key(u)
  if k in used:continue
  # Limit to component-category standalone processor / packaging listings.
  if not re.search(r'/\d+-225-',u):continue
  if re.search(r'gaming.?pc|komplett.?pc|mainboard.*bundle|bundle.*mainboard|\brtx\b|\bgtx\b|laptop|notebook|mini.?pc',t,re.I):continue
  if not re.search(r'cpu|prozessor|processor|ryzen|intel|ovp|boxed|core|\bi[3579][ -]',t,re.I):continue
  rows.append({'id':'h6p'+batch+'-'+str(len(rows)+1).zfill(3),'sourceUrl':u,'label':p['label'],'stratumHint':'main','titleHint':t,'discoveryPage':p['sourceUrl']});used.add(k);n+=1
  if n>=4:break
c.save(c.RUN/f'pages-input-{batch}.json',rows);print('new standalone pages',len(rows),'labels',len({r['label'] for r in rows}),flush=True)
