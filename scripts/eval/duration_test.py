#!/usr/bin/env python3
"""
Test 1 (Uji Durasi Suara Input): EER tiap backbone saat suara UJI dipotong
menjadi 1, 3, dan 5 detik, sementara suara ENROLLMENT tetap utuh -- sama
seperti di aplikasi: daftar dengan rekaman panjang, verifikasi dengan frasa
pendek.

Trial set dan embedding utuh diambil dari hasil Test 3
(scripts/eval/embeddings_<backbone>.json dari extract_embeddings.py), jadi
pasangan uji identik di Test 1 dan Test 3. Untuk setiap trial (file1, file2):
file1 = enrollment (embedding utuh), file2 = suara uji (N detik pertama).
Similarity dan EER dihitung dengan fungsi yang sama dengan compute_eer.py.

Selain EER per durasi, dilaporkan juga FAR/FRR pada:
- threshold EER durasi penuh (results_<backbone>.json dari Test 3): seberapa
  jauh threshold yang di-tuning dengan audio panjang meleset kalau pengguna
  cuma bicara singkat;
- threshold flat 70% (similarity_percentage, = cosine 0,4) untuk ketiga
  model -- analisis tambahan saja, bukan hasil utama (EER per model).

Dataset harus berisi klip yang >= durasi terpanjang (lihat
prepare_echofake_subset.py); klip yang lebih pendek dipakai utuh dan
dihitung di 'clips_shorter_than_duration'.

Embedding potongan disimpan ke embeddings_duration_<backbone>.json supaya
analisis lanjutan (bootstrap CI, minDCF di paper_stats.py) tidak perlu
mengekstrak ulang.

Usage:
    python scripts/eval/duration_test.py --backbone all
    python scripts/eval/duration_test.py --backbone wavlm --durations 1 3 5
"""

import os
import sys
import json
import argparse
import tempfile

import numpy as np
import soundfile as sf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(SCRIPT_DIR)
sys.path.insert(0, SCRIPTS_DIR)
sys.path.insert(0, SCRIPT_DIR)

from extract_embeddings import BACKBONES, get_verifier_for_backbone  # noqa: E402
from compute_eer import compute_similarity  # noqa: E402
from evaluate_aasist import calculate_eer_manual  # noqa: E402


def _rates_at(y_true, y_scores, threshold):
    """FAR/FRR (persen) pada threshold skala [0,1] (similarity_percentage / 100)."""
    y_true = np.asarray(y_true)
    accept = np.asarray(y_scores) >= threshold
    far = float(np.mean(accept[y_true == 0])) * 100
    frr = float(np.mean(~accept[y_true == 1])) * 100
    return {'threshold_similarity_percentage': round(threshold * 100, 4),
            'far_percentage': round(far, 4), 'frr_percentage': round(frr, 4)}


def _score_stats(y_true, y_scores):
    y_true, s = np.asarray(y_true), np.asarray(y_scores) * 2 - 1  # kembali ke cosine mentah
    return {'mean_cosine_target': round(float(s[y_true == 1].mean()), 4),
            'mean_cosine_nontarget': round(float(s[y_true == 0].mean()), 4)}


def run_backbone(backbone, durations, embeddings_dir, flat_threshold_pct, output_path):
    emb_path = os.path.join(embeddings_dir, f'embeddings_{backbone}.json')
    res_path = os.path.join(embeddings_dir, f'results_{backbone}.json')
    for p in (emb_path, res_path):
        if not os.path.exists(p):
            sys.exit(f"{p} belum ada. Jalankan Test 3 dulu (extract_embeddings.py + compute_eer.py).")

    with open(emb_path, encoding='utf-8') as f:
        data = json.load(f)
    with open(res_path, encoding='utf-8') as f:
        full_result = json.load(f)

    files = list(data['files'].keys())
    full_emb = {fp: np.array(v['embedding']) for fp, v in data['files'].items()}
    trials = data['trials']
    y_true = [t['is_same'] for t in trials]
    full_thresh = full_result['threshold_similarity_percentage'] / 100
    flat_thresh = flat_threshold_pct / 100

    print(f"\n=== {backbone}: {len(files)} file, {len(trials)} trial "
          f"({sum(y_true)} target) ===")

    # Referensi durasi penuh (= Test 3): EER/threshold dari results JSON, FAR/FRR flat dihitung ulang
    full_scores = [(compute_similarity(full_emb[t['file1']], full_emb[t['file2']]) + 1) / 2 for t in trials]
    rows = {'full': {
        'eer_percentage': round(full_result['eer_percentage'], 4),
        'threshold_similarity_percentage': round(full_result['threshold_similarity_percentage'], 4),
        'threshold_cosine_similarity': round(full_result['threshold_cosine_similarity'], 4),
        'at_flat_threshold': _rates_at(y_true, full_scores, flat_thresh),
        **_score_stats(y_true, full_scores),
    }}

    verifier = get_verifier_for_backbone(backbone)
    crop_embeddings = {}

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_wav = os.path.join(tmp_dir, 'crop.wav')
        for dur in durations:
            crop_emb, shorter = {}, 0
            for i, fp in enumerate(files, 1):
                x, sr = sf.read(fp, dtype='int16')  # int16 -> tulis ulang tanpa re-quantize
                n = int(round(dur * sr))
                if len(x) < n:
                    shorter += 1
                sf.write(tmp_wav, x[:n], sr, subtype='PCM_16')
                crop_emb[fp] = verifier.extract_embedding(tmp_wav)
                print(f"  {dur} s: ekstraksi {i}/{len(files)}", end='\r')
            print()
            crop_embeddings[f'{dur}s'] = {fp: e.tolist() for fp, e in crop_emb.items()}

            scores = [(compute_similarity(full_emb[t['file1']], crop_emb[t['file2']]) + 1) / 2 for t in trials]
            print(f"  {dur} s: menghitung EER...")
            eer, eer_thresh = calculate_eer_manual(y_true, scores)
            rows[f'{dur}s'] = {
                'eer_percentage': round(eer * 100, 4),
                'threshold_similarity_percentage': round(eer_thresh * 100, 4),
                'threshold_cosine_similarity': round(eer_thresh * 2 - 1, 4),
                'at_full_length_eer_threshold': _rates_at(y_true, scores, full_thresh),
                'at_flat_threshold': _rates_at(y_true, scores, flat_thresh),
                **_score_stats(y_true, scores),
                'clips_shorter_than_duration': shorter,
            }
            print(f"  {dur} s: EER {eer * 100:.2f}%")

    result = {
        'backbone': backbone,
        'dataset_dir': data['dataset_dir'],
        'total_trials': len(trials),
        'total_target': int(sum(y_true)),
        'total_nontarget': len(trials) - int(sum(y_true)),
        'protocol': 'enrollment = klip utuh (file1), uji = N detik pertama klip file2',
        'flat_threshold_similarity_percentage': flat_threshold_pct,
        'results': rows,
    }
    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    crop_path = os.path.join(os.path.dirname(output_path), f'embeddings_duration_{backbone}.json')
    with open(crop_path, 'w', encoding='utf-8') as f:
        json.dump({'backbone': backbone, 'protocol': result['protocol'],
                   'embeddings': crop_embeddings}, f)
    print(f"  Hasil disimpan ke: {output_path} (+ {os.path.basename(crop_path)})")
    return result


def print_summary(results, flat_threshold_pct):
    print("\n" + "=" * 104)
    print("      RINGKASAN UJI DURASI (TEST 1) -- enrollment utuh, suara uji dipotong")
    print("=" * 104)
    print(f"{'Model':<10}{'Durasi':>8}{'EER(%)':>9}{'Thr(cos)':>10}"
          f"{'FAR@thrPenuh':>14}{'FRR@thrPenuh':>14}"
          f"{'FAR@' + str(flat_threshold_pct) + '%':>11}{'FRR@' + str(flat_threshold_pct) + '%':>11}"
          f"{'cos tgt':>9}{'cos non':>9}")
    for r in results:
        for dur, row in r['results'].items():
            at_full = row.get('at_full_length_eer_threshold')
            far_full = f"{at_full['far_percentage']:.2f}" if at_full else '-'
            frr_full = f"{at_full['frr_percentage']:.2f}" if at_full else '-'
            print(f"{r['backbone']:<10}{dur:>8}{row['eer_percentage']:>9.2f}"
                  f"{row['threshold_cosine_similarity']:>10.4f}{far_full:>14}{frr_full:>14}"
                  f"{row['at_flat_threshold']['far_percentage']:>11.2f}"
                  f"{row['at_flat_threshold']['frr_percentage']:>11.2f}"
                  f"{row['mean_cosine_target']:>9.4f}{row['mean_cosine_nontarget']:>9.4f}")
    print("=" * 104)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Test 1: EER per durasi suara uji")
    parser.add_argument('--backbone', required=True, choices=list(BACKBONES.keys()) + ['all'])
    parser.add_argument('--durations', type=float, nargs='+', default=[1, 3, 5],
                         help='Durasi potongan suara uji (detik)')
    parser.add_argument('--embeddings-dir', default=SCRIPT_DIR,
                         help='Folder embeddings_<backbone>.json & results_<backbone>.json (Test 3)')
    parser.add_argument('--flat-threshold', type=float, default=70.0,
                         help='Threshold flat (skala similarity_percentage) untuk analisis tambahan')
    parser.add_argument('--output-dir', default=SCRIPT_DIR,
                         help='Default: scripts/eval/ (results_duration_<backbone>.json)')
    args = parser.parse_args()

    durations = [int(d) if float(d).is_integer() else d for d in args.durations]
    backbones = list(BACKBONES.keys()) if args.backbone == 'all' else [args.backbone]
    all_results = [
        run_backbone(bb, durations, args.embeddings_dir, args.flat_threshold,
                     os.path.join(args.output_dir, f'results_duration_{bb}.json'))
        for bb in backbones
    ]
    print_summary(all_results, args.flat_threshold)
