#!/usr/bin/env python3
"""
Titik operasi FAR rendah + koreksi multiple comparison untuk paper (revisi
reviewer). Tidak mengekstrak ulang apa pun: memakai embedding Test 3
(embeddings_<backbone>.json) dan hasil paper_stats.py.

Yang dihitung:
- FRR pada FAR = 1% dan 0,1% (durasi penuh) untuk tiap backbone, dengan
  threshold-nya (cosine) dan 95% CI bootstrap PER PEMBICARA (skema sama
  dengan paper_stats.py: 1.000 replikasi, seed 2026). Threshold dipilih
  sebagai skor terendah yang FAR-nya masih <= target, lalu FRR dihitung pada
  threshold itu.
- p-value Holm untuk 12 uji EER berpasangan di results_paper_stats.json.
  p bootstrap = 0 dibaca sebagai p < 1/replikasi, dan untuk koreksi dipakai
  batas atas 1/replikasi (konservatif).

Usage:
    python scripts/eval/operating_points.py
"""

import os
import sys
import json
import argparse

import numpy as np

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from paper_stats import load_backbone, SortedTrials, DISPLAY  # noqa: E402

FAR_TARGETS = (0.01, 0.001)


def frr_at_far(st, target, w=None):
    """FRR (fraksi) dan threshold (skala [0,1]) pada titik FAR <= target dengan threshold terendah."""
    tp, fp, P, N = st._cum(w)
    far = fp / N
    ok = np.nonzero(far <= target)[0]
    if ok.size == 0:  # bahkan threshold tertinggi sudah melewati target
        return 1.0, float('inf')
    k = ok[-1]  # FAR naik saat threshold turun -> indeks terakhir yang masih memenuhi
    return float(1 - tp[k] / P), float(st.s[st.last][k])


def holm(pvals, floor):
    """Holm step-down; p=0 diganti batas atas `floor`. Mengembalikan p terkoreksi (urutan asli)."""
    p = np.maximum(np.asarray(pvals, dtype=float), floor)
    m = len(p)
    order = np.argsort(p, kind='stable')
    adj = np.empty(m)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * p[i]))
        adj[i] = running
    return adj


def main():
    parser = argparse.ArgumentParser(description='FRR @ FAR rendah + koreksi Holm')
    parser.add_argument('--backbones', nargs='+', default=['ecapa_official', 'resnet34', 'wavlm'])
    parser.add_argument('--bootstrap', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--eval-dir', default=SCRIPT_DIR)
    args = parser.parse_args()

    models = {bb: load_backbone(bb, args.eval_dir) for bb in args.backbones}
    ref = models[args.backbones[0]]
    st = {bb: SortedTrials(m['scores']['full'], m['labels']) for bb, m in models.items()}

    point = {}
    for bb in models:
        point[bb] = {}
        for far in FAR_TARGETS:
            frr, thr = frr_at_far(st[bb], far)
            point[bb][f'far_{far}'] = {'frr_percentage': frr * 100, 'threshold_cosine': thr * 2 - 1}

    # bootstrap per pembicara (bobot trial = m_a * m_b), sama dengan paper_stats.py
    speakers = sorted(set(ref['spk']))
    idx = {s: i for i, s in enumerate(speakers)}
    fspk = np.array([idx[s] for s in ref['spk']])
    s1, s2 = fspk[ref['idx1']], fspk[ref['idx2']]
    rng = np.random.default_rng(args.seed)
    boot = {(bb, far): np.empty(args.bootstrap) for bb in models for far in FAR_TARGETS}
    for b in range(args.bootstrap):
        mult = np.bincount(rng.integers(0, len(speakers), len(speakers)), minlength=len(speakers))
        w = (mult[s1] * mult[s2]).astype(np.int64)
        for bb in models:
            for far in FAR_TARGETS:
                boot[(bb, far)][b] = frr_at_far(st[bb], far, w)[0] * 100
    for bb in models:
        for far in FAR_TARGETS:
            lo, hi = np.percentile(boot[(bb, far)], [2.5, 97.5])
            point[bb][f'far_{far}'].update(ci95_low=float(lo), ci95_high=float(hi))

    with open(os.path.join(args.eval_dir, 'results_paper_stats.json'), encoding='utf-8') as f:
        stats = json.load(f)
    tests = [t for t in stats['pairwise_tests'] if t['metric'] == 'eer']
    reps = stats['bootstrap']['replicates']
    adj = holm([t['p_value_bootstrap'] for t in tests], 1.0 / reps)
    holm_rows = []
    for t, a in zip(tests, adj):
        holm_rows.append({'model_a': t['model_a'], 'model_b': t['model_b'], 'condition': t['condition'],
                          'p_raw': t['p_value_bootstrap'], 'p_raw_is_upper_bound': t['p_value_bootstrap'] == 0,
                          'p_holm': float(a), 'significant_holm_5pct': bool(a < 0.05)})

    out = {'far_targets': list(FAR_TARGETS), 'bootstrap': {'replicates': args.bootstrap, 'seed': args.seed, 'unit': 'speaker'},
           'trials': int(len(ref['labels'])), 'nontarget': int((ref['labels'] == 0).sum()),
           'operating_points': point, 'holm': {'m_tests': len(tests), 'tests': holm_rows}}
    path = os.path.join(args.eval_dir, 'results_operating_points.json')
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(out, f, indent=2)

    print(f"{'Model':<16}{'FRR@FAR=1% [95% CI]':>26}{'thr':>9}{'FRR@FAR=0.1% [95% CI]':>28}{'thr':>9}")
    for bb in models:
        a, b_ = point[bb]['far_0.01'], point[bb]['far_0.001']
        print(f"{DISPLAY[bb]:<16}{a['frr_percentage']:>8.2f} [{a['ci95_low']:.2f}-{a['ci95_high']:.2f}]{a['threshold_cosine']:>12.4f}"
              f"{b_['frr_percentage']:>10.2f} [{b_['ci95_low']:.2f}-{b_['ci95_high']:.2f}]{b_['threshold_cosine']:>12.4f}")
    print('\nHolm (12 uji EER):')
    for r in holm_rows:
        raw = '<0.001' if r['p_raw_is_upper_bound'] else f"{r['p_raw']:.3f}"
        print(f"  {DISPLAY[r['model_a']]:<11} - {DISPLAY[r['model_b']]:<14}{r['condition']:>5}: p={raw:>7}  p_holm={r['p_holm']:.3f}"
              f"  {'SIGNIFIKAN' if r['significant_holm_5pct'] else 'tidak'}")
    print(f'\nTersimpan: {path}')


if __name__ == '__main__':
    main()
