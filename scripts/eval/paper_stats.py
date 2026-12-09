#!/usr/bin/env python3
"""
Analisis statistik untuk bagian Result & Discussion paper, dari embedding
hasil Test 3 (embeddings_<backbone>.json) dan Test 1
(embeddings_duration_<backbone>.json), plus hasil Test 2
(results_resource_benchmark_*.json). Tidak mengekstrak ulang apa pun.

Yang dihitung, per backbone dan per kondisi (full, 1s, 3s, 5s):
- EER + threshold: replikasi persis calculate_eer_manual (evaluate_aasist.py),
  divektorkan; hasil kondisi full dicek sama dengan results_<backbone>.json.
- minDCF ternormalisasi (C_miss = C_fa = 1) untuk P_target 0,01 dan 0,05.
- 95% confidence interval lewat bootstrap PER PEMBICARA (pembicara
  di-resample dengan pengembalian; trial antar file dari pembicara terpilih
  diberi bobot m_a * m_b), karena trial yang berbagi pembicara tidak
  independen. Replikasi yang sama dipakai untuk semua backbone sehingga
  selisih antar model bisa diuji berpasangan (CI selisih tidak memuat 0 ->
  beda signifikan pada alpha 5%).
- Real-Time Factor (RTF) = waktu inferensi 1 embedding / durasi audio.
- Analisis kesalahan (kondisi full, threshold EER): false accept dengan skor
  tertinggi dan false reject dengan skor terendah, berikut statistik akustik
  kasar tiap file, untuk didengarkan manual.

Usage:
    python scripts/eval/paper_stats.py
    python scripts/eval/paper_stats.py --bootstrap 2000 --backbones ecapa_official resnet34 wavlm
"""

import os
import sys
import csv
import json
import argparse

import numpy as np
import soundfile as sf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

DISPLAY = {
    'ecapa_official': 'ECAPA-TDNN',
    'resnet34': 'ResNet-34',
    'wavlm': 'WavLM-Base-SV',
    'ecapa': 'ECAPA-TDNN (Voica, fine-tuned)',
}
P_TARGETS = (0.01, 0.05)


def cosine_matrix_scores(emb_a, emb_b, idx1, idx2):
    a = emb_a / (np.linalg.norm(emb_a, axis=1, keepdims=True) + 1e-10)
    b = emb_b / (np.linalg.norm(emb_b, axis=1, keepdims=True) + 1e-10)
    return np.einsum('ij,ij->i', a[idx1], b[idx2])


class SortedTrials:
    """Skor terurut menurun sekali saja; bootstrap hanya mengganti bobot."""

    def __init__(self, scores, labels):
        self.order = np.argsort(-scores, kind='stable')
        self.s = scores[self.order]
        self.y = labels[self.order].astype(np.int64)
        # indeks terakhir tiap run nilai yang sama (= set(y_scores) di calculate_eer_manual)
        self.last = np.r_[np.nonzero(np.diff(self.s) != 0)[0], len(self.s) - 1]

    def _cum(self, w):
        w = np.ones(len(self.s), dtype=np.int64) if w is None else w[self.order]
        tp = np.cumsum(w * self.y)[self.last]
        fp = np.cumsum(w * (1 - self.y))[self.last]
        return tp, fp, tp[-1], fp[-1]

    def eer(self, w=None):
        """Sama dengan calculate_eer_manual: threshold menurun, ambil |FNR-FPR| minimum pertama."""
        tp, fp, P, N = self._cum(w)
        fnr = 1 - tp / P
        fpr = fp / N
        k = int(np.argmin(np.abs(fnr - fpr)))
        if np.abs(fnr - fpr)[k] >= 1.0:  # tidak pernah memperbarui min_diff = 1.0
            return 1.0, 0.5
        return float((fpr[k] + fnr[k]) / 2), float(self.s[self.last][k])

    def min_dcf(self, p_target, w=None):
        tp, fp, P, N = self._cum(w)
        p_miss = np.r_[1.0, 1 - tp / P]  # titik pertama = tolak semua
        p_fa = np.r_[0.0, fp / N]
        dcf = p_miss * p_target + p_fa * (1 - p_target)
        k = int(np.argmin(dcf))
        thr = float(self.s[self.last][k - 1]) if k > 0 else float('inf')
        return float(dcf[k] / min(p_target, 1 - p_target)), thr


def load_backbone(backbone, eval_dir):
    with open(os.path.join(eval_dir, f'embeddings_{backbone}.json'), encoding='utf-8') as f:
        data = json.load(f)
    files = list(data['files'].keys())
    pos = {fp: i for i, fp in enumerate(files)}
    full = np.array([data['files'][fp]['embedding'] for fp in files], dtype=np.float64)
    spk = [data['files'][fp]['spk_id'] for fp in files]
    idx1 = np.array([pos[t['file1']] for t in data['trials']])
    idx2 = np.array([pos[t['file2']] for t in data['trials']])
    labels = np.array([t['is_same'] for t in data['trials']], dtype=np.int64)

    conditions = {'full': full}
    dur_path = os.path.join(eval_dir, f'embeddings_duration_{backbone}.json')
    if os.path.exists(dur_path):
        with open(dur_path, encoding='utf-8') as f:
            dur = json.load(f)['embeddings']
        for cond, embs in dur.items():
            conditions[cond] = np.array([embs[fp] for fp in files], dtype=np.float64)

    # enrollment = embedding utuh file1; suara uji = embedding kondisi untuk file2
    scores = {cond: (cosine_matrix_scores(full, emb, idx1, idx2) + 1) / 2
              for cond, emb in conditions.items()}
    return {'files': files, 'spk': spk, 'idx1': idx1, 'idx2': idx2,
            'labels': labels, 'scores': scores, 'dataset_dir': data['dataset_dir']}


def acoustic_stats(path):
    """Statistik kasar: durasi, level RMS (dBFS), estimasi SNR dari persentil energi frame 25 ms."""
    x, sr = sf.read(path, dtype='float32')
    frame, hop = int(0.025 * sr), int(0.010 * sr)
    n = 1 + max(0, (len(x) - frame) // hop)
    idx = np.arange(frame)[None, :] + hop * np.arange(n)[:, None]
    e = np.mean(x[idx] ** 2, axis=1) + 1e-12
    return {
        'duration_s': round(len(x) / sr, 2),
        'rms_dbfs': round(float(10 * np.log10(np.mean(x ** 2) + 1e-12)), 1),
        'snr_est_db': round(float(10 * np.log10(np.percentile(e, 90) / np.percentile(e, 10))), 1),
    }


def main():
    parser = argparse.ArgumentParser(description="Statistik paper: EER/minDCF + bootstrap CI, RTF, error analysis")
    parser.add_argument('--backbones', nargs='+', default=['ecapa_official', 'resnet34', 'wavlm'])
    parser.add_argument('--extra-backbones', nargs='*', default=['ecapa'],
                         help='Dilaporkan tanpa uji berpasangan (mis. ECAPA versi aplikasi)')
    parser.add_argument('--bootstrap', type=int, default=1000)
    parser.add_argument('--seed', type=int, default=2026)
    parser.add_argument('--top-errors', type=int, default=10)
    parser.add_argument('--eval-dir', default=SCRIPT_DIR)
    args = parser.parse_args()

    models = {bb: load_backbone(bb, args.eval_dir) for bb in args.backbones}
    extras = {bb: load_backbone(bb, args.eval_dir) for bb in args.extra_backbones
              if os.path.exists(os.path.join(args.eval_dir, f'embeddings_{bb}.json'))}

    ref = models[args.backbones[0]]
    for bb, m in {**models, **extras}.items():
        if m['files'] != ref['files'] or not np.array_equal(m['idx1'], ref['idx1']) \
                or not np.array_equal(m['idx2'], ref['idx2']):
            sys.exit(f"Trial set {bb} berbeda dengan {args.backbones[0]} -- tidak bisa dibandingkan berpasangan.")

    # --- Titik estimasi + verifikasi terhadap compute_eer.py -----------------------------------
    sorted_cache, point = {}, {}
    for bb, m in {**models, **extras}.items():
        point[bb] = {}
        for cond, s in m['scores'].items():
            st = SortedTrials(s, m['labels'])
            sorted_cache[(bb, cond)] = st
            eer, thr = st.eer()
            row = {'eer_percentage': eer * 100, 'threshold_similarity_percentage': thr * 100,
                   'threshold_cosine_similarity': thr * 2 - 1}
            for p in P_TARGETS:
                dcf, dthr = st.min_dcf(p)
                row[f'min_dcf_p{p}'] = dcf
                row[f'min_dcf_p{p}_threshold_cosine'] = dthr * 2 - 1
            point[bb][cond] = row
        with open(os.path.join(args.eval_dir, f'results_{bb}.json'), encoding='utf-8') as f:
            saved = json.load(f)
        if abs(saved['eer_percentage'] - point[bb]['full']['eer_percentage']) > 1e-9 or \
                abs(saved['threshold_similarity_percentage'] - point[bb]['full']['threshold_similarity_percentage']) > 1e-9:
            sys.exit(f"EER {bb} tidak sama dengan results_{bb}.json -- periksa implementasi.")
    print("Cek: EER & threshold kondisi full identik dengan results_<backbone>.json (compute_eer.py).")

    # --- Bootstrap per pembicara --------------------------------------------------------------
    speakers = sorted(set(ref['spk']))
    spk_index = {s: i for i, s in enumerate(speakers)}
    file_spk = np.array([spk_index[s] for s in ref['spk']])
    t_spk1, t_spk2 = file_spk[ref['idx1']], file_spk[ref['idx2']]
    rng = np.random.default_rng(args.seed)
    conds = list(models[args.backbones[0]]['scores'].keys())
    metrics = ['eer'] + [f'min_dcf_p{p}' for p in P_TARGETS]
    boot = {(bb, c, mt): np.empty(args.bootstrap) for bb in models for c in conds for mt in metrics}

    print(f"Bootstrap {args.bootstrap}x atas {len(speakers)} pembicara...")
    for b in range(args.bootstrap):
        mult = np.bincount(rng.integers(0, len(speakers), len(speakers)), minlength=len(speakers))
        w = (mult[t_spk1] * mult[t_spk2]).astype(np.int64)
        for bb in models:
            for c in conds:
                st = sorted_cache[(bb, c)]
                boot[(bb, c, 'eer')][b] = st.eer(w)[0]
                for p in P_TARGETS:
                    boot[(bb, c, f'min_dcf_p{p}')][b] = st.min_dcf(p, w)[0]

    def ci(arr, scale=1.0):
        lo, hi = np.percentile(arr * scale, [2.5, 97.5])
        return {'ci95_low': float(lo), 'ci95_high': float(hi), 'bootstrap_std': float(np.std(arr * scale))}

    for bb in models:
        for c in conds:
            point[bb][c]['eer_ci'] = ci(boot[(bb, c, 'eer')], 100)
            for p in P_TARGETS:
                point[bb][c][f'min_dcf_p{p}_ci'] = ci(boot[(bb, c, f'min_dcf_p{p}')])

    pairwise = []
    names = list(models)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b_ = names[i], names[j]
            for c in conds:
                for mt in metrics:
                    scale = 100 if mt == 'eer' else 1
                    d = (boot[(a, c, mt)] - boot[(b_, c, mt)]) * scale
                    lo, hi = np.percentile(d, [2.5, 97.5])
                    p_two = float(min(1.0, 2 * min(np.mean(d <= 0), np.mean(d >= 0))))
                    pairwise.append({
                        'model_a': a, 'model_b': b_, 'condition': c, 'metric': mt,
                        'diff_point': (point[a][c][mt if mt != 'eer' else 'eer_percentage']
                                       - point[b_][c][mt if mt != 'eer' else 'eer_percentage']),
                        'diff_ci95_low': float(lo), 'diff_ci95_high': float(hi),
                        'p_value_bootstrap': p_two, 'significant_5pct': bool(lo > 0 or hi < 0),
                    })

    # --- RTF dari Test 2 ----------------------------------------------------------------------
    rtf = {}
    for d in (1, 3, 5):
        for variant, sfx in (('flush', '_flush'), ('no_flush', '')):
            rows = []
            for fname in (f'results_resource_benchmark_{d}s{sfx}.json', f'results_resource_benchmark_{d}s{sfx}_ecapa_official.json'):
                p = os.path.join(args.eval_dir, fname)
                if os.path.exists(p):
                    with open(p, encoding='utf-8') as f:
                        rows += json.load(f)
            for r in rows:
                lat = r['single_embedding_latency_ms']
                rtf.setdefault(r['backbone'], {}).setdefault(variant, {})[f'{d}s'] = {
                    'latency_ms_mean': lat['mean'], 'latency_ms_std': lat['std'],
                    'pair_latency_ms_mean': r['pair_matching_latency_ms_mean'],
                    'rtf': lat['mean'] / (d * 1000), 'ram_peak_mb': r['ram_peak_mb'],
                }

    # --- Analisis kesalahan (kondisi full, threshold EER) -------------------------------------
    meta_path = os.path.join(ref['dataset_dir'], 'metadata.csv')
    meta = {}
    if os.path.exists(meta_path):
        with open(meta_path, encoding='utf-8') as f:
            meta = {r['file']: r for r in csv.DictReader(f)}
    stats_cache = {}

    def file_info(fp):
        if fp not in stats_cache:
            name = os.path.splitext(os.path.basename(fp))[0]
            stats_cache[fp] = {'file': name, 'common_voice_clip': meta.get(name, {}).get('common_voice_clip', ''),
                               **acoustic_stats(fp)}
        return stats_cache[fp]

    error_rows, overlap = [], {}
    error_sets = {}
    for bb, m in models.items():
        s, y = m['scores']['full'], m['labels']
        thr = point[bb]['full']['threshold_similarity_percentage'] / 100
        fa = np.nonzero((y == 0) & (s >= thr))[0]
        fr = np.nonzero((y == 1) & (s < thr))[0]
        error_sets[bb] = {'fa': set(fa.tolist()), 'fr': set(fr.tolist())}
        fr_spk = {}
        for t in fr:
            fr_spk[m['spk'][m['idx1'][t]]] = fr_spk.get(m['spk'][m['idx1'][t]], 0) + 1
        overlap[bb] = {'false_accepts': int(len(fa)), 'false_rejects': int(len(fr)),
                       'false_rejects_per_speaker': dict(sorted(fr_spk.items(), key=lambda kv: -kv[1]))}
        top_fa = fa[np.argsort(-s[fa])][:args.top_errors]
        top_fr = fr[np.argsort(s[fr])][:args.top_errors]
        for kind, idxs in (('false_accept', top_fa), ('false_reject', top_fr)):
            for rank, t in enumerate(idxs, 1):
                f1, f2 = m['files'][m['idx1'][t]], m['files'][m['idx2'][t]]
                i1, i2 = file_info(f1), file_info(f2)
                error_rows.append({
                    'model': DISPLAY[bb], 'type': kind, 'rank': rank,
                    'cosine': round(float(s[t] * 2 - 1), 4), 'threshold_cosine': round(thr * 2 - 1, 4),
                    'speaker_1': m['spk'][m['idx1'][t]], 'file_1': i1['file'], 'cv_clip_1': i1['common_voice_clip'],
                    'dur_1': i1['duration_s'], 'rms_dbfs_1': i1['rms_dbfs'], 'snr_est_db_1': i1['snr_est_db'],
                    'speaker_2': m['spk'][m['idx2'][t]], 'file_2': i2['file'], 'cv_clip_2': i2['common_voice_clip'],
                    'dur_2': i2['duration_s'], 'rms_dbfs_2': i2['rms_dbfs'], 'snr_est_db_2': i2['snr_est_db'],
                })
    all_fa = set.intersection(*(e['fa'] for e in error_sets.values()))
    all_fr = set.intersection(*(e['fr'] for e in error_sets.values()))

    # Statistik akustik semua file vs file yang terlibat false reject di semua model
    all_stats = [file_info(fp) for fp in ref['files']]
    fr_files = {ref['files'][ref['idx1'][t]] for t in all_fr} | {ref['files'][ref['idx2'][t]] for t in all_fr}
    fr_stats = [file_info(fp) for fp in fr_files]

    def mean_of(rows, key):
        return round(float(np.mean([r[key] for r in rows])), 2) if rows else None

    target_scores = np.vstack([models[bb]['scores']['full'][models[bb]['labels'] == 1] for bb in names])
    corr = np.corrcoef(target_scores)

    result = {
        'trials': int(len(ref['labels'])), 'targets': int(ref['labels'].sum()),
        'speakers': len(speakers), 'files': len(ref['files']),
        'bootstrap': {'replicates': args.bootstrap, 'seed': args.seed, 'unit': 'speaker',
                      'ci': 'percentile 2.5-97.5'},
        'min_dcf_params': {'p_targets': list(P_TARGETS), 'c_miss': 1, 'c_fa': 1, 'normalized': True},
        'point_estimates': point,
        'pairwise_tests': pairwise,
        'rtf': rtf,
        'error_analysis': {
            'per_model': overlap,
            'false_accepts_common_to_all_models': len(all_fa),
            'false_rejects_common_to_all_models': len(all_fr),
            'target_score_correlation': {f'{names[i]}~{names[j]}': round(float(corr[i, j]), 3)
                                         for i in range(len(names)) for j in range(i + 1, len(names))},
            'acoustics_all_files_mean': {k: mean_of(all_stats, k) for k in ('duration_s', 'rms_dbfs', 'snr_est_db')},
            'acoustics_files_in_common_false_rejects_mean': {k: mean_of(fr_stats, k)
                                                              for k in ('duration_s', 'rms_dbfs', 'snr_est_db')},
        },
    }
    out_json = os.path.join(args.eval_dir, 'results_paper_stats.json')
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    out_csv = os.path.join(args.eval_dir, 'error_analysis.csv')
    with open(out_csv, 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(error_rows[0].keys()))
        writer.writeheader()
        writer.writerows(error_rows)

    # --- Ringkasan ----------------------------------------------------------------------------
    print("\n" + "=" * 100)
    print(f"{'Model':<16}{'Kondisi':>8}{'EER% [95% CI]':>24}{'minDCF0.01 [95% CI]':>26}{'minDCF0.05':>12}{'Thr(cos)':>10}")
    for bb in {**models, **extras}:
        for c, r in point[bb].items():
            e_ci = r.get('eer_ci')
            d_ci = r.get('min_dcf_p0.01_ci')
            e_txt = f"{r['eer_percentage']:.2f} [{e_ci['ci95_low']:.2f}-{e_ci['ci95_high']:.2f}]" if e_ci else f"{r['eer_percentage']:.2f}"
            d_txt = f"{r['min_dcf_p0.01']:.3f} [{d_ci['ci95_low']:.3f}-{d_ci['ci95_high']:.3f}]" if d_ci else f"{r['min_dcf_p0.01']:.3f}"
            print(f"{DISPLAY[bb][:15]:<16}{c:>8}{e_txt:>24}{d_txt:>26}{r['min_dcf_p0.05']:>12.3f}{r['threshold_cosine_similarity']:>10.4f}")
    print("-" * 100)
    print("Uji berpasangan EER (selisih A - B, poin persentase):")
    for p in pairwise:
        if p['metric'] == 'eer':
            print(f"  {DISPLAY[p['model_a']]:<12} - {DISPLAY[p['model_b']]:<14} {p['condition']:>5}: "
                  f"{p['diff_point']:+6.2f} [{p['diff_ci95_low']:+.2f}, {p['diff_ci95_high']:+.2f}] "
                  f"p={p['p_value_bootstrap']:.3f} {'SIGNIFIKAN' if p['significant_5pct'] else 'tidak signifikan'}")
    print("-" * 100)
    print(f"Error analysis: FA sama di semua model = {len(all_fa)}, FR sama di semua model = {len(all_fr)}")
    print(f"Hasil: {out_json}\n       {out_csv}")


if __name__ == '__main__':
    main()
