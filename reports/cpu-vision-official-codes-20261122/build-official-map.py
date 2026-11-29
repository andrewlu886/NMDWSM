"""Build an official-only lookup from saved primary-source evidence; never infer from observed labels."""
import collections, datetime, hashlib, json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent.parent
RUN = REPO / 'models/cpu-vision/runs/20261122-train-v4'
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def write(p, x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
labels = read(RUN/'metadata.json')['labels']
observed = read(RUN/'observed-sku-codes.json')['observed']
intel = read(ROOT/'intel-source-audit.json')
amd = read(ROOT/'amd-source-audit.json')
assert all(x['status']=='verified' for x in intel)
assert len(amd)==50 and all('fields' in x for x in amd)
# The separately opened official product page explicitly displays both the name and tray OPN.
tr_text = read(ROOT/'amd-threadripper-3960x-page.json')
assert 'AMD Ryzen™ Threadripper™ 3960X' in tr_text and 'L598:     100-000000010' in tr_text
amd += [{'sku':'Threadripper-3960X', 'url':'https://www.amd.com/en/support/downloads/drivers.html/processors/ryzen-threadripper/ryzen-threadripper-3000-series/amd-ryzen-threadripper-3960x.html',
         'fields':{'Tray':'100-000000010','Boxed':'100-100000010WOF'}, 'sourceFile':'amd-threadripper-3960x-page.json',
         'sourceType':'AMD official product specifications', 'webRef':'saved official page, lines 515-516 and 592-598'}]
lookup={}; evidence={}; per_model=collections.defaultdict(list); qdf=[]
def add(code, sku, url, field, source, stepping=None):
    if code in lookup: assert lookup[code]['sku']==sku, (code, lookup[code],sku)
    lookup[code]={'sku':sku, 'url':url}
    item={'code':code,'sku':sku,'url':url,'field':field,'sourceFile':source}
    if stepping: item['stepping']=stepping
    evidence.setdefault(code,[]).append(item)
    if item not in per_model[sku]: per_model[sku].append(item)
for x in intel:
    for r in x['records']:
        code=r['Spec Code']
        if re.fullmatch(r'Q[A-Z0-9]{3}',code):
            qdf.append({'sku':x['sku'],'url':x['url'],**r});continue
        assert re.fullmatch(r'S[A-Z0-9]{4}',code), code
        add(code,x['sku'],x['url'],'Spec Code',x['sourceFile'],r.get('Stepping'))
for x in amd:
    for field,value in x['fields'].items():
        codes=re.findall(r'100-\d{9}[A-Z]*|YD[A-Z0-9]+',value)
        assert codes,(x,field)
        for code in codes: add(code,x['sku'],x['url'],'Product ID '+field,x['sourceFile'])
assert set(labels)<=set(per_model), set(labels)-set(per_model)
audit=[];unverified=[]
for code,claims in observed.items():
    row={'code':code,'observedClaims':claims}
    if code not in lookup:
        row.update(status='unverified', reason='未找到 Intel ARK ordering / AMD 官方產品規格的明確對照；不得以圖片、二手資料或記憶補入。',
                   officialCodesForObservedSku={s:sorted({v['code'] for v in per_model[s]}) for s in claims},
                   queries=[f'site:intel.com "{code}" ordering',f'Intel {code} S spec'],
                   evidenceFile='reports/cpu-vision-official-codes-20261122/suspect-code-searches.json')
        unverified.append(row)
    else:
        row['official']=lookup[code]
        row['status']='verified' if set(claims)=={lookup[code]['sku']} else 'conflict'
        row['supportedBy114Classes']=lookup[code]['sku'] in labels
    audit.append(row)
assert len(audit)==118
stats=dict(collections.Counter(x['status'] for x in audit))
summary={'date':'2026-11-22','modelClasses':len(labels),'coveredClasses':len(set(labels)&set(per_model)),
         'observedCodes':len(observed),'observedAudit':stats,'officialLookupCodes':len(lookup),
         'intelProductionCodes':sum(k.startswith('S') for k in lookup),'amdProductIds':sum(not k.startswith('S') for k in lookup),
         'addedCodesAbsentFromObserved':len(set(lookup)-set(observed)),
         'outside114Classes':sorted(set(per_model)-set(labels)),
         'scope':'查核日官方訂購/規格頁列出的全部生產 S-spec/stepping 與 AMD Tray/Boxed/MPK Product IDs；未宣稱涵蓋官方未公開或已移除的歷史碼。',
         'amdSourceNote':'部分舊型號的官方規格位於 AMD 該產品 Drivers and Downloads 頁之 Specifications/Product IDs，未使用驅動程式版本或下載任何套件。',
         'qdfPolicy':'四字元 Q 開頭碼屬 QDF 工程樣品，不混入生產 S-spec；另存 intel-qdf-codes.json。',
         'qdfDefinitionUrl':'https://www.intel.com/content/dam/www/public/us/en/documents/specification-updates/atom-c2000-family-spec-update.pdf'}
write(RUN/'official-sku-codes.json',dict(sorted(lookup.items())))
write(RUN/'official-sku-codes-unverified.json',{'unverified':unverified})
write(ROOT/'observed-code-audit.json',audit)
write(ROOT/'official-code-evidence.json',evidence)
write(ROOT/'official-codes-by-model.json',{s:per_model[s] for s in labels})
write(ROOT/'intel-qdf-codes.json',qdf)
write(ROOT/'official-summary.json',summary)
lines=['# CPU 官方識別碼查核（2026-11-22）','',
       f"已逐筆處理 118 組觀察碼：{stats.get('verified',0)} 組與原廠一致、{stats.get('conflict',0)} 組對應別的型號、{stats.get('unverified',0)} 組未核實。114/114 類都有官方識別碼，正式查表共 {len(lookup)} 個碼（含盒裝、散片、MPK 與 3 個觀察碼實際對應的範圍外型號）。",'',
       '正式檔為純 `{code: {sku, url}}`，不含 unverified 或說明鍵；未核實另存在同一 run 的 official-sku-codes-unverified.json。來源和 stepping 在本目錄 official-code-evidence.json / official-codes-by-model.json。', '',
       '## 必須隔離的觀察對照','', '| 識別碼 | 圖片觀察標籤 | 官方結果 | 處理 |','|---|---|---|---|']
for x in audit:
    if x['status']=='verified': continue
    off=x.get('official'); result=f"[{off['sku']}]({off['url']})" if off else '未核實'
    lines.append(f"| {x['code']} | {', '.join(x['observedClaims'])} | {result} | {'拒用原對照；實際型號不在 114 類內' if off else '不得採用此碼'} |")
lines += ['', '正式查表保留這 3 個範圍外的真實型號，方便偵測錯標及回覆不支援。呼叫端必須先檢查 `sku in metadata.labels`，不得把範圍外型號映射到最接近的現有類別。圖片及既有審查記錄均未改動。', '',
          '## 完整性與使用邊界','', summary['scope'], '',summary['amdSourceNote'],'',summary['qdfPolicy'],
          f"Intel 對 S-spec 與 QDF 的定義見[原廠說明]({summary['qdfDefinitionUrl']})。",'',
          '所有 AMD 碼保留前綴與尾碼，不將 100-100…BOX 推算成 100-000…；型號標籤的 PRO 位置、X3D2 Dual Edition 簡寫只在明確的產品對照中使用。Intel 同一型號多個 stepping 分別列出，含頁面上的 Retired and discontinued。', '',
          '## 114 類官方碼（括號為 Intel stepping）','', '| 型號 | S-spec / OPN / 產品 ID | 原廠來源 |','|---|---|---|']
for sku in labels:
    vals=per_model[sku]; codes=sorted({x['code']+(f" ({x['stepping']})" if x.get('stepping') else '') for x in vals})
    lines.append(f"| {sku} | {', '.join(codes)} | [原廠]({vals[0]['url']}) |")
(ROOT/'official-code-review.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
print(json.dumps(summary,ensure_ascii=True));print('ISSUES',json.dumps([x for x in audit if x['status']!='verified'],ensure_ascii=True))
