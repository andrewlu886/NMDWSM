# B (no Gemma, existing results) vs B+Gemma (website fusion flow, w-results.json), same images and model
import json, os, collections
import run_w as w

RUNS = os.path.dirname(w.RUN)
wres = {(r['set'], r['sha256']): r for r in json.load(open(os.path.join(w.RUN, 'w-results.json'), encoding='utf-8'))}
b = {('fixedComparisonTest', r['sha256']): r['B'] for r in json.load(open(os.path.join(RUNS, '20261127-text-v3-ab/ab-results.json'), encoding='utf-8')) if r['set'] == 'fixedComparisonTest'}
b.update({('blind', r['sha256']): r['B'] for r in json.load(open(os.path.join(RUNS, '20261127-blind-test/blind-results.json'), encoding='utf-8'))})


def norm(v):
    return w.canon_label(v) if v else None


summary = collections.defaultdict(lambda: collections.Counter())
diffs = []
for key, r in wres.items():
    group = r['set'] if r['set'] == 'fixedComparisonTest' else f"blind-{r['class']}"
    for arm, ans in (('B', norm(b[key]['label']) if b[key]['accepted'] else None), ('B_gemma', r['W_B_gemma']['model'])):
        c = summary[(group, arm)]
        c['n'] += 1
        if ans:
            c['answered'] += 1
            c['correct' if ans == r['truth'] else 'wrong'] += 1
        if arm == 'B_gemma' and r['W_B_gemma']['method']:
            c[r['W_B_gemma']['method']] += 1
        if arm == 'B_gemma':
            c['seconds'] += r['W_B_gemma']['seconds']
    bans = norm(b[key]['label']) if b[key]['accepted'] else None
    if bans != r['W_B_gemma']['model']:
        diffs.append({'set': group, 'path': os.path.basename(r['path']), 'truth': r['truth'], 'B': bans,
                      'B_gemma': r['W_B_gemma']['model'], 'method': r['W_B_gemma']['method'], 'gemma': r['analysis'][:200]})
out = {f'{g}|{a}': dict(c) for (g, a), c in sorted(summary.items())}
json.dump({'summary': out, 'diffs': diffs}, open(os.path.join(w.RUN, 'compare-b-summary.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
for k, v in out.items():
    print(k, v)
print('diffs', len(diffs))
for d in diffs:
    print(d['set'], d['path'], 'truth', d['truth'], '| B', d['B'], '| B+G', d['B_gemma'], d['method'])
