import concurrent.futures, datetime, hashlib, html, json, pathlib, re, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', s))).strip()
def fetch(row):
    sku = row.get('sku') or re.search(r'Intel (.*?) ordering', row['q']).group(1).replace('Core ', '')
    token = sku.lower().replace('-', '').replace(' ', '')
    urls = list(dict.fromkeys(row.get('urls', [])))
    urls = [u for u in urls if token in u.lower().replace('-', '').replace('processor', '').replace('core', '')]
    if not urls:
        return {'sku': sku, 'status': 'no-matching-url', 'query': row['q']}
    url = urls[0]
    path = ROOT / ('intel-' + sku.replace(' ', '_') + '.html')
    try:
        if path.exists():
            b = path.read_bytes()
        else:
            r = urllib.request.urlopen(url, timeout=25)
            if '/ordering.html' not in r.url: raise ValueError('redirected outside ordering page: ' + r.url)
            b = r.read(); path.write_bytes(b)
        text = b.decode('utf-8')
        title = clean(re.search(r'<title>(.*?)</title>', text, re.S).group(1))
        if token not in title.lower().replace('-', '').replace(' ', '').replace('processor', '').replace('core', ''):
            raise ValueError('title mismatch: ' + title)
        records = []
        for table in re.findall(r'<table\b[^>]*>.*?</table>', text, re.S):
            pairs = []
            for tr in re.findall(r'<tr\b[^>]*>.*?</tr>', table, re.S):
                th = re.search(r'<th\b[^>]*>(.*?)</th>', tr, re.S)
                td = re.search(r'<td\b[^>]*>(.*?)</td>', tr, re.S)
                if th and td: pairs.append((clean(th.group(1)), clean(td.group(1))))
            d = dict(pairs)
            if 'Spec Code' in d:
                records.append({k: d[k] for k in ['Spec Code', 'Stepping', 'Ordering Code', 'Shipping Media'] if k in d})
        if not records:
            for table in re.findall(r'<table\b[^>]*>.*?</table>', text, re.S):
                t = clean(table)
                m = re.search(r'Ordering Code (\S+) Spec Code (\S+) Shipping Media (\S+) Stepping (\S+)', t)
                if m: records.append(dict(zip(['Ordering Code','Spec Code','Shipping Media','Stepping'],m.groups())))
        if not records:
            for m in re.finditer(r'Ordering Code (\S+) Spec Code (\S+) Shipping Media (\S+) Stepping (\S+)', clean(text)):
                records.append(dict(zip(['Ordering Code','Spec Code','Shipping Media','Stepping'],m.groups())))
        if not records: raise ValueError('no explicit Spec Code table')
        result = {'sku': sku, 'url': url, 'title': title, 'records': records,
                  'status': 'verified', 'retrievedUtc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'sourceFile': str(path.relative_to(ROOT)), 'sha256': hashlib.sha256(b).hexdigest()}
        print(json.dumps({'sku': sku, 'codes': sorted({x['Spec Code'] for x in records})}), flush=True)
        return result
    except Exception as e:
        print(json.dumps({'sku': sku, 'error': str(e)}), flush=True)
        return {'sku': sku, 'url': url, 'status': 'fetch-error', 'error': str(e)}

rows=[]
for p in ROOT.glob('discovery*.json'):
    if 'amd' not in p.name: rows += json.loads(p.read_text(encoding='utf-8'))
unique={}
for x in rows:
    key=x.get('sku') or re.search(r'Intel (.*?) ordering', x['q']).group(1).replace('Core ', '')
    unique[key]=x
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool: results=list(pool.map(fetch, unique.values()))
(ROOT/'intel-source-audit.json').write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
print('TOTAL',len(results),'VERIFIED',sum(x['status']=='verified' for x in results))
