"""Regression checks for crossread_v2: Codex review counterexamples (reports/cpu-crossread-phase1-review-20261122).

Run: python scripts/cpu_vision/check_crossread_v2.py <official-sku-codes.json>
"""
import json
import sys
from pathlib import Path
import numpy as np
from crossread_v2 import decide, partial_identity, retake_reply
from text_v3 import load_official

REVIEW = Path(__file__).resolve().parents[2] / 'reports' / 'cpu-crossread-phase1-review-20261122'


def gemma(*lines, legibility='clear', done='stop'):
    return {'status': 'ok', 'doneReason': done, 'lines': [{'text': t, 'legibility': legibility} for t in lines]}


def main():
    table = load_official(sys.argv[1])
    labels = ['i5-12400', 'i5-12400F', 'i5-12600K']
    probs = np.array([0.4, 0.5, 0.1])
    policy = {'topK': 3, 'ocrMinConfidence': 0.3, 'enabled': True, 'allowFamily': False, 'allowBrand': False}
    failures = []

    def expect(name, mode, easy, g, want_label, policy=policy):
        label, reason, _ = decide(mode, easy, lambda: g, labels, table, policy, 0.6, probs)
        if label != want_label:
            failures.append(f'{name} [{mode}]: got {label} ({reason}), want {want_label}')

    # Codex synthetic counterexamples: every one must reject in every mode that sees the evidence. A Gemma-only
    # veto cannot exist in modes that never ask Gemma about an accepted image (easy, rescue_only); that is a known
    # property of those modes, reported with their results, not a gate bug.
    for case in json.loads((REVIEW / 'synthetic-decision-counterexamples.json').read_text(encoding='utf-8')):
        g = {**case['gemma'], 'doneReason': 'stop'}
        modes = ('veto_rescue', 'strict') if case['name'] == 'gemma_outside_class_printed_model_not_vetoed' \
            else ('easy', 'veto_rescue', 'rescue_only', 'strict')
        for mode in modes:
            expect(case['name'], mode, [tuple(x) for x in case['easy']], g, None, {**policy, 'enabled': case['policy']['enabled']})
    # Schema failures are unread images, not crashes or reads.
    for bad in [{'status': 'ok', 'doneReason': 'stop', 'lines': [{'text': 'i5-12400F'}]},
                {'status': 'ok', 'doneReason': 'stop', 'lines': [{'text': 'i5-12400F', 'legibility': 'sharp'}]},
                {'status': 'ok', 'doneReason': 'stop', 'lines': [{'text': 'x' * 161, 'legibility': 'clear'}]},
                {'status': 'ok', 'doneReason': 'stop', 'lines': [{'text': 'i5-12400F', 'legibility': 'clear'}] * 65},
                {'status': 'ok', 'doneReason': 'length', 'lines': [{'text': 'i5-12400F', 'legibility': 'clear'}]}]:
        expect('schema', 'veto_rescue', [('i5-12400F', 0.01)], bad, None)
    # Positive controls: the gate still accepts clean agreement and a genuine rescue.
    expect('clean', 'easy', [('Intel Core i5-12400F', 0.95)], None, 'i5-12400F')
    expect('rescue', 'veto_rescue', [('i5-12400F', 0.3)], gemma('i5-12400F'), 'i5-12400F')
    expect('rescue via code', 'veto_rescue', [('SRL4W', 0.3)], gemma('i5-12400F'), 'i5-12400F')
    expect('veto', 'veto_rescue', [('i5-12400F', 0.95)], gemma('i5-12400'), None)
    expect('strict both', 'strict', [('i5-12400F', 0.95)], gemma('i5-12400F'), 'i5-12400F')
    expect('strict one', 'strict', [('i5-12400F', 0.95)], gemma(), None)
    # Partial identity counterexamples: no wrong family/series.
    for case in json.loads((REVIEW / 'synthetic-partial-counterexamples.json').read_text(encoding='utf-8')):
        identity = partial_identity([tuple(x) for x in case['lines']], None)
        if case['name'] in ('cross_engine_brand_and_family_conflict', 'series_without_brand') and identity:
            failures.append(f"{case['name']}: {identity}")
        if case['name'] == 'two_amd_families_first_wins' and 'family' in identity:
            failures.append(f"{case['name']}: {identity}")
        if case['name'] == 'unrelated_generation_combined_with_ryzen' and 'series' in identity:
            failures.append(f"{case['name']}: {identity}")
    real = {'3.0GHz box': ([('AMD Ryzen 5 5500X3D', 0.9), ('3.0 GHz', 0.9)], {'brand': 'AMD', 'family': 'Ryzen 5'})}
    for name, (lines, want) in real.items():
        got = partial_identity(lines, None)
        if got != want:
            failures.append(f'{name}: {got} != {want}')
    if 'tail' in retake_reply('text_not_clear_enough', {}):
        failures.append('reply wording')
    print('\n'.join(failures) or 'all checks passed')
    sys.exit(1 if failures else 0)


if __name__ == '__main__':
    main()
