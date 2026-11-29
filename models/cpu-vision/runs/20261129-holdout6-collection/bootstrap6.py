from pathlib import Path
run=Path(__file__).resolve().parent
old=run.parent/'20261128-holdout5-collection'
for source,target in [('collect5.py','collect6.py'),('catalog5.py','catalog6.py'),('fetch_stream5.py','fetch_stream6.py')]:
 text=(old/source).read_text('utf-8').replace('import collect5 as c','import collect6 as c')
 if source=='collect5.py':text=text.replace("DEST=BASE/'cpu-holdout5'","DEST=BASE/'cpu-holdout6'")
 with (run/target).open('x',encoding='utf-8') as f:f.write(text)
print('Initialized new holdout6 helpers; no old file edited')
