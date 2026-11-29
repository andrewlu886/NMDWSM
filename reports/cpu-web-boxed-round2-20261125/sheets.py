"""Analysis contact sheets only. Original image files are read-only."""
import json,sys
from pathlib import Path
from PIL import Image,ImageDraw
P=Path(__file__).resolve().parent
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
source=read(P/sys.argv[1]);source=source['rows'] if isinstance(source,dict) else source
prefix=sys.argv[2]
if len(sys.argv)>3 and sys.argv[3]=='legacy':
 models={r['model'] for r in source};source=[r for r in read(P.parents[1]/'models/cpu-vision/runs/20261125-u245-topup/split-plan.json')['rows'] if any('/'+m+'/' in r['path'].replace('\\','/') for m in models)]
 with (P/(prefix+'-index.json')).open('x',encoding='utf-8') as f:json.dump(source,f,ensure_ascii=False,indent=2)
rows=[r for r in source if r.get('path')]
for start in range(0,len(rows),16):
 part=rows[start:start+16];im=Image.new('RGB',(1200,290*((len(part)+3)//4)),'white');draw=ImageDraw.Draw(im)
 for i,r in enumerate(part):
  with Image.open(r['path']) as x:x=x.convert('RGB');x.thumbnail((295,255));im.paste(x,((i%4)*300,(i//4)*290))
  label=(r.get('model','')+' '+r.get('sha256','')[:10]) if r.get('model') else (str(start+i)+' '+Path(r['path']).name.encode('ascii','replace').decode())
  draw.text(((i%4)*300,(i//4)*290+256),label,fill='black')
 out=P/f'{prefix}-{start:03}.jpg'
 assert not out.exists()
 im.save(out)
 print(str(out))
print('rows',len(rows))
