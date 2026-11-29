"""Collect only product links matching requested CPU models; omit account data."""
import concurrent.futures
import json
from html.parser import HTMLParser
from urllib.parse import urljoin
from codex_collect import get, save, OUT

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.current = None
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.current = [dict(attrs).get('href', ''), []]
    def handle_data(self, data):
        if self.current:
            self.current[1].append(data)
    def handle_endtag(self, tag):
        if tag == 'a' and self.current:
            href, parts = self.current
            title = ' '.join(parts)
            if '/item/' in href and any(k in title.lower() for k in ['13900ks', '12900ks']):
                self.links.append({'url': href, 'title': title.strip()})
            self.current = None

pages = [
    'https://paypayfleamarket.yahoo.co.jp/search/CORE%20i9%2013900',
    'https://paypayfleamarket.yahoo.co.jp/search/z790%20ddr4',
    'https://paypayfleamarket.yahoo.co.jp/search/Bios?page=33',
]
def one(url):
    try:
        data, final, _ = get(url, 12000000)
        parser = Links()
        parser.feed(data.decode('utf-8', 'replace'))
        return {'sourceUrl': url, 'links': [{**r, 'url': urljoin(final, r['url'])} for r in parser.links]}
    except Exception as e:
        return {'sourceUrl': url, 'error': str(e)}
with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    results = list(pool.map(one, pages))
save(OUT / 'codex-product-links-01.json', results)
print(json.dumps(results, ensure_ascii=True))
