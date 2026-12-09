#!/usr/bin/env python3
"""
Siapkan dataset uji speaker verification untuk Test 1 (durasi) dan Test 3
(EER) di paper, dari klip bonafide EchoFake (= Common Voice 17.0 en, direkam
relawan lewat browser/HP masing-masing, lisensi MIT / CC0).

Kenapa EchoFake: uji durasi memakai potongan 1, 3, dan 5 detik (arahan
dosen), jadi setiap klip harus punya >= 5 detik suara. Dataset uji tim
(test_dataset_375, subset ASVspoof 2021) mediannya cuma 2,9 detik dan hanya
11 file yang >= 5 detik.

Langkah:
1. Ambil klip bonafide EchoFake split eval (closed + open set) dari
   metadata.csv hasil scripts/aasist_dataset/prepare_public_datasets.py.
2. Buang hening di awal/akhir dengan trim_silence() yang sama dengan
   preprocessing AASIST (-40 dB dari frame terkeras, margin 0,1 detik),
   supaya potongan "1 detik" benar-benar berisi suara, bukan hening.
3. Pertahankan klip yang durasinya setelah trim >= --min-duration.
4. Pilih acak (seed tetap) --speakers pembicara yang punya >= --clips klip
   lolos, lalu --clips klip per pembicara.
5. Tulis <output>/asli_<KEY>.flac (16 kHz mono, sudah di-trim), labels.txt
   berformat "<spk_id> asli_<KEY>" (format yang dibaca evaluate_ecapa.py dan
   eval/extract_embeddings.py), metadata.csv, summary.json, serta klip
   benchmark/bench_{1,3,5}s.flac untuk eval/benchmark_resource.py.

Usage:
    python scripts/eval/prepare_echofake_subset.py --source "C:\\xampp\\htdocs\\voica\\datasets\\aasist_publik_siap"
"""

import os
import sys
import csv
import json
import random
import argparse
from collections import defaultdict

import numpy as np
import soundfile as sf

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SCRIPTS_DIR = os.path.dirname(SCRIPT_DIR)
PROJECT_DIR = os.path.dirname(SCRIPTS_DIR)
sys.path.insert(0, SCRIPTS_DIR)

from antispoofing.aasist_preprocess import trim_silence, SR  # noqa: E402 (reuse, not duplicate)

BENCHMARK_DURATIONS = (1, 3, 5)


def load_audio(path: str) -> np.ndarray:
    x, sr = sf.read(path, dtype='int16')
    if sr != SR or x.ndim != 1:
        raise ValueError(f"{path}: harus 16 kHz mono (sr={sr}, shape={x.shape})")
    return x


def trimmed(x_int16: np.ndarray) -> np.ndarray:
    """trim_silence() bekerja di float; potongan dikembalikan sebagai int16 asli (tanpa re-quantize)."""
    x_float = x_int16.astype(np.float32) / 32768.0
    y = trim_silence(x_float)
    if len(y) == len(x_float):
        return x_int16
    # trim_silence mengembalikan view x[start:end]; start = selisih alamat memori / ukuran elemen
    start = (y.ctypes.data - x_float.ctypes.data) // x_float.itemsize
    return x_int16[start:start + len(y)]


def prepare(source: str, output: str, speakers: int, clips: int, min_duration: float, seed: int):
    meta_path = os.path.join(source, 'metadata.csv')
    flac_dir = os.path.join(source, 'flac')

    # Kandidat: bonafide EchoFake split eval, durasi mentah sudah >= min_duration
    by_speaker = defaultdict(list)
    seen_original = set()
    with open(meta_path, encoding='utf-8') as f:
        for row in csv.DictReader(f):
            if row['source'] != 'EF' or row['label'] != 'bonafide' or row['split'] != 'eval':
                continue
            if row['speaker'] in ('', '-') or float(row['duration_s']) < min_duration:
                continue
            # Satu klip Common Voice hanya boleh dipakai sekali
            original = row['original'].split(':')[-1]
            if original in seen_original:
                continue
            seen_original.add(original)
            by_speaker[row['speaker']].append(row)

    candidates = sorted(spk for spk, rows in by_speaker.items() if len(rows) >= clips)
    print(f"Kandidat: {len(candidates)} pembicara dengan >= {clips} klip >= {min_duration} s (sebelum trim)")

    rng = random.Random(seed)
    rng.shuffle(candidates)

    selected = []  # (spk, row, audio_trimmed)
    for spk in candidates:
        if len(selected) // clips >= speakers:
            break
        ok = []
        for row in sorted(by_speaker[spk], key=lambda r: r['key']):
            y = trimmed(load_audio(os.path.join(flac_dir, row['key'] + '.flac')))
            if len(y) / SR >= min_duration:
                ok.append((row, y))
        if len(ok) < clips:
            continue
        for row, y in rng.sample(ok, clips):
            selected.append((spk, row, y))

    n_speakers = len(selected) // clips
    if n_speakers < speakers:
        sys.exit(f"Hanya dapat {n_speakers} pembicara yang lolos (diminta {speakers}).")

    os.makedirs(os.path.join(output, 'benchmark'), exist_ok=True)
    selected.sort(key=lambda t: (t[0], t[1]['key']))

    labels, meta_rows = [], []
    for spk, row, y in selected:
        name = 'asli_' + row['key']
        sf.write(os.path.join(output, name + '.flac'), y, SR, format='FLAC', subtype='PCM_16')
        labels.append(f"{spk} {name}")
        meta_rows.append({
            'file': name,
            'speaker': spk,
            'subset': row['subset'],
            'common_voice_clip': row['original'].split(':')[-1],
            'duration_raw_s': round(float(row['duration_s']), 3),
            'duration_trimmed_s': round(len(y) / SR, 3),
        })

    with open(os.path.join(output, 'labels.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(labels) + '\n')
    with open(os.path.join(output, 'metadata.csv'), 'w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(meta_rows[0].keys()))
        writer.writeheader()
        writer.writerows(meta_rows)

    # Klip benchmark (Test 2): N detik pertama dari klip pertama
    bench_src = selected[0][2]
    for d in BENCHMARK_DURATIONS:
        sf.write(os.path.join(output, 'benchmark', f'bench_{d}s.flac'), bench_src[:d * SR], SR,
                 format='FLAC', subtype='PCM_16')

    durations = np.array([m['duration_trimmed_s'] for m in meta_rows])
    n = len(selected)
    summary = {
        'source': 'EchoFake bonafide (Common Voice 17.0 en), split eval',
        'seed': seed,
        'min_duration_s': min_duration,
        'trim': 'scripts/antispoofing/aasist_preprocess.trim_silence (-40 dB, margin 0.1 s)',
        'speakers': n_speakers,
        'clips_per_speaker': clips,
        'files': n,
        'trials_total': n * (n - 1) // 2,
        'trials_target': n_speakers * clips * (clips - 1) // 2,
        'trials_nontarget': n * (n - 1) // 2 - n_speakers * clips * (clips - 1) // 2,
        'duration_trimmed_s': {
            'min': float(durations.min()), 'median': float(np.median(durations)),
            'mean': round(float(durations.mean()), 3), 'max': float(durations.max()),
        },
        'benchmark_source_file': meta_rows[0]['file'],
    }
    with open(os.path.join(output, 'summary.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=2)

    print(json.dumps(summary, indent=2))
    print(f"\nDataset siap di: {output}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Siapkan subset EchoFake untuk Test 1 & Test 3")
    parser.add_argument('--source', required=True,
                        help='Folder aasist_publik_siap (berisi metadata.csv dan flac/)')
    parser.add_argument('--output', default=os.path.join(PROJECT_DIR, 'datasets', 'speaker_eval_echofake'))
    parser.add_argument('--speakers', type=int, default=50)
    parser.add_argument('--clips', type=int, default=4, help='Jumlah klip per pembicara')
    parser.add_argument('--min-duration', type=float, default=5.0,
                        help='Durasi minimal (detik) setelah trim hening')
    parser.add_argument('--seed', type=int, default=2026)
    args = parser.parse_args()

    prepare(args.source, args.output, args.speakers, args.clips, args.min_duration, args.seed)
