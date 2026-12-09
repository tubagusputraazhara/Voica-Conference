#!/usr/bin/env python3
"""
Gambar untuk paper (format kolom IEEE), dari results_paper_stats.json
(paper_stats.py) dan embedding Test 3:

  fig_eer_vs_duration    EER (+95% CI bootstrap) per durasi suara uji      -> bagian 4.2
  fig_latency_vs_duration latency 1 embedding (rata-rata +/- std) per durasi -> bagian 4.3
  fig_tradeoff           EER vs latency per pasang, Pareto frontier         -> bagian 4.5
  fig_det                kurva DET (FAR vs FRR, skala probit), durasi penuh -> bagian 4.1
  fig_pipeline           diagram alur sistem verifikasi                    -> bagian 3.1

Warna = tiga slot pertama palet kategorikal default skill dataviz (lolos
validasi all-pairs); tiap model juga punya penanda dan gaya garis sendiri
supaya tetap terbaca saat dicetak hitam-putih. Disimpan sebagai PNG 300 dpi
dan PDF (vektor).

Usage:
    python scripts/eval/paper_figures.py
"""

import os
import sys
import json
import argparse

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from scipy.stats import norm  # noqa: E402

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPT_DIR)
from paper_stats import load_backbone, DISPLAY  # noqa: E402

MODELS = ['ecapa_official', 'resnet34', 'wavlm']
STYLE = {
    'ecapa_official': {'color': '#2a78d6', 'marker': 'o', 'ls': '-'},
    'resnet34': {'color': '#eb6834', 'marker': 's', 'ls': '--'},
    'wavlm': {'color': '#1baf7a', 'marker': '^', 'ls': ':'},
}
TEXT = '#0b0b0b'
TEXT_2 = '#52514e'
GRID = '#e2e1dc'
COL_W = 3.5     # lebar satu kolom IEEE (inci)
FULL_W = 7.16   # lebar dua kolom IEEE (inci)


def setup_style():
    plt.rcParams.update({
        'font.family': 'serif',
        'font.serif': ['Times New Roman', 'Times', 'DejaVu Serif'],
        'font.size': 8, 'axes.titlesize': 8, 'axes.labelsize': 8,
        'xtick.labelsize': 7, 'ytick.labelsize': 7, 'legend.fontsize': 7,
        'axes.edgecolor': TEXT_2, 'axes.labelcolor': TEXT, 'xtick.color': TEXT_2, 'ytick.color': TEXT_2,
        'axes.spines.top': False, 'axes.spines.right': False,
        'axes.grid': True, 'grid.color': GRID, 'grid.linewidth': 0.5,
        'axes.axisbelow': True, 'lines.linewidth': 1.4, 'lines.markersize': 5,
        'figure.dpi': 150, 'savefig.dpi': 300, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.02,
        'pdf.fonttype': 42,
    })


def save(fig, out_dir, name):
    for ext in ('png', 'pdf'):
        fig.savefig(os.path.join(out_dir, f'{name}.{ext}'))
    plt.close(fig)
    print(f"  {name}.png / .pdf")


def fig_eer_vs_duration(stats, out_dir):
    conds = ['1s', '3s', '5s', 'full']
    labels = ['1 s', '3 s', '5 s', 'Full\n(median 5.9 s)']
    fig, ax = plt.subplots(figsize=(COL_W, 2.4))
    offsets = dict(zip(MODELS, (-0.07, 0.0, 0.07)))
    for bb in MODELS:
        pe = stats['point_estimates'][bb]
        x = np.arange(len(conds)) + offsets[bb]
        y = np.array([pe[c]['eer_percentage'] for c in conds])
        lo = np.array([pe[c]['eer_ci']['ci95_low'] for c in conds])
        hi = np.array([pe[c]['eer_ci']['ci95_high'] for c in conds])
        st = STYLE[bb]
        ax.errorbar(x, y, yerr=[y - lo, hi - y], color=st['color'], ls=st['ls'], marker=st['marker'],
                    mec='white', mew=0.8, capsize=2, elinewidth=0.8, label=DISPLAY[bb], zorder=3)
    ax.set_xticks(range(len(conds)), labels)
    ax.set_xlim(-0.3, len(conds) - 0.7)
    ax.set_ylim(bottom=0)
    ax.set_xlabel('Test utterance duration (enrollment: full clip)')
    ax.set_ylabel('EER (%)')
    ax.legend(frameon=False, loc='upper right')
    save(fig, out_dir, 'fig_eer_vs_duration')


def fig_latency_vs_duration(stats, out_dir):
    durs = [1, 3, 5]
    fig, ax = plt.subplots(figsize=(COL_W, 2.3))
    for bb in MODELS:
        r = stats['rtf'][bb]['flush']
        y = np.array([r[f'{d}s']['latency_ms_mean'] for d in durs])
        e = np.array([r[f'{d}s']['latency_ms_std'] for d in durs])
        st = STYLE[bb]
        ax.errorbar(durs, y, yerr=e, color=st['color'], ls=st['ls'], marker=st['marker'], mec='white',
                    mew=0.8, capsize=2, elinewidth=0.8, label=DISPLAY[bb], zorder=3)
        ax.annotate(f"{y[-1]:.0f} ms", (durs[-1], y[-1]), xytext=(5, 0), textcoords='offset points',
                    va='center', fontsize=6.5, color=TEXT_2)
    ax.set_xticks(durs, [f'{d} s' for d in durs])
    ax.set_xlim(0.6, 5.9)
    ax.set_ylim(bottom=0)
    ax.set_xlabel('Input audio duration')
    ax.set_ylabel('Latency per embedding (ms)')
    ax.legend(frameon=False, loc='upper left')
    save(fig, out_dir, 'fig_latency_vs_duration')


def pareto_mask(lat, eer):
    """Titik Pareto-optimal: tidak ada model lain yang latency DAN EER-nya lebih rendah (atau sama, salah satu lebih rendah)."""
    n = len(lat)
    return [not any((lat[j] <= lat[i] and eer[j] <= eer[i]) and (lat[j] < lat[i] or eer[j] < eer[i])
                    for j in range(n) if j != i) for i in range(n)]


def fig_tradeoff(stats, out_dir):
    durs = [1, 3, 5]
    fig, axes = plt.subplots(1, 3, figsize=(FULL_W, 2.3))
    for ax, d in zip(axes, durs):
        lat = [stats['rtf'][bb]['flush'][f'{d}s']['pair_latency_ms_mean'] for bb in MODELS]
        lat_e = [2 * stats['rtf'][bb]['flush'][f'{d}s']['latency_ms_std'] for bb in MODELS]
        pe = [stats['point_estimates'][bb][f'{d}s'] for bb in MODELS]
        eer = [p['eer_percentage'] for p in pe]
        mask = pareto_mask(lat, eer)
        for i, bb in enumerate(MODELS):
            st = STYLE[bb]
            ci_hi = pe[i]['eer_ci']['ci95_high']
            ax.errorbar(lat[i], eer[i], xerr=lat_e[i],
                        yerr=[[eer[i] - pe[i]['eer_ci']['ci95_low']], [ci_hi - eer[i]]],
                        color=st['color'], marker=st['marker'], ms=6, mec=st['color'],
                        mfc=st['color'] if mask[i] else 'white', mew=1.2, capsize=2, elinewidth=0.8,
                        ls='none', zorder=3, label=DISPLAY[bb] if d == durs[0] else None)
            # ECAPA & ResNet berdekatan: ECAPA di ujung atas CI-nya, ResNet di samping penanda
            if bb == 'ecapa_official':
                xy, off, ha, va = (lat[i], ci_hi), (3, 1), 'left', 'bottom'
            elif bb == 'resnet34':
                xy, off, ha, va = (lat[i], eer[i]), (7, 0), 'left', 'center'
            else:
                xy, off, ha, va = (lat[i], ci_hi), (0, 3), 'center', 'bottom'
            ax.annotate(DISPLAY[bb], xy, xytext=off, textcoords='offset points', ha=ha, va=va,
                        fontsize=6.5, color=TEXT)
        ax.set_title(f'Test audio = {d} s', color=TEXT)
        ax.set_xlabel('Latency per pair (ms)')
        ax.set_xlim(0, max(lat) * 1.35)
        ax.set_ylim(0, max(p['eer_ci']['ci95_high'] for p in pe) * 1.15)
    axes[0].set_ylabel('EER (%)')
    handles, lbls = axes[0].get_legend_handles_labels()
    fig.legend(handles, lbls, frameon=False, loc='upper center', ncol=3, bbox_to_anchor=(0.5, 1.08))
    # Arti penanda penuh/berongga dan error bar dijelaskan di caption paper
    fig.tight_layout()
    save(fig, out_dir, 'fig_tradeoff')


def fig_pipeline(out_dir):
    """Diagram alur verifikasi (bagian 3.1): bukan grafik data, jadi hanya teks + panah."""
    from matplotlib.patches import FancyBboxPatch

    fig, ax = plt.subplots(figsize=(COL_W, 2.8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0.75, 10)
    ax.axis('off')
    ax.grid(False)

    def box(x, top, w, h, title, detail=None, fc='white'):
        """Kotak dengan judul di atas dan rincian (boleh multi-baris) di bawahnya."""
        ax.add_patch(FancyBboxPatch((x - w / 2, top - h), w, h, fc=fc, ec=TEXT_2, lw=0.8,
                                    boxstyle='round,pad=0.02,rounding_size=0.2'))
        if detail:
            ax.text(x, top - 0.22, title, ha='center', va='top', fontsize=7, color=TEXT, weight='bold')
            ax.text(x, top - 0.72, detail, ha='center', va='top', fontsize=6, color=TEXT_2, linespacing=1.3)
        else:
            ax.text(x, top - h / 2, title, ha='center', va='center', fontsize=7, color=TEXT, weight='bold')
        return top - h  # sisi bawah

    def arrow(x1, y1, x2, y2):
        ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                    arrowprops=dict(arrowstyle='-|>', color=TEXT_2, lw=0.8, shrinkA=0, shrinkB=0))

    mx, mw, gap = 3.35, 6.5, 0.55
    steps = [
        ('Test utterance', '16 kHz mono; first 1, 3, or 5 s in the duration test', 1.2, 'white'),
        ('Model-specific preprocessing',
         'ECAPA-TDNN: 80-dim Fbank + mean norm.\nResNet-34: Fbank (inside model)\n'
         'WavLM-Base-SV: normalized raw waveform', 2.05, 'white'),
        ('Speaker embedding network', 'ECAPA-TDNN (192-d)  |  ResNet-34 (256-d)\nWavLM-Base-SV (512-d)',
         1.6, '#f3f2ef'),
        ('Cosine similarity  s', None, 0.8, 'white'),
        ('Decision', 'accept if s ≥ θ (model-specific), else reject', 1.2, 'white'),
    ]
    top, centers = 9.9, []
    for title, detail, h, fc in steps:
        bottom = box(mx, top, mw, h, title, detail, fc)
        centers.append((top, bottom))
        top = bottom - gap
    for (_, b1), (t2, _) in zip(centers, centers[1:]):
        arrow(mx, b1, mx, t2)

    emb_top, emb_bottom = centers[2]
    cos_top, cos_bottom = centers[3]
    cos_y = (cos_top + cos_bottom) / 2
    bx, bw, bh = 8.4, 2.9, 2.4
    b_top = (emb_top + emb_bottom) / 2 + bh / 2
    b_bottom = box(bx, b_top, bw, bh, 'Enrollment',
                   'registration utterance\n→ same preprocessing\nand network\n→ stored embedding')
    ax.plot([bx, bx], [b_bottom, cos_y], color=TEXT_2, lw=0.8)
    arrow(bx, cos_y, mx + mw / 2, cos_y)
    save(fig, out_dir, 'fig_pipeline')


def fig_det(eval_dir, stats, out_dir):
    ticks = np.array([0.1, 0.5, 1, 2, 5, 10, 20, 40])
    lim = (0.05, 60)
    fig, ax = plt.subplots(figsize=(COL_W, 3.0))
    for bb in MODELS:
        m = load_backbone(bb, eval_dir)
        s, y = m['scores']['full'], m['labels']
        order = np.argsort(-s)
        tp = np.cumsum(y[order] == 1)
        fp = np.cumsum(y[order] == 0)
        far = fp / fp[-1] * 100
        frr = (1 - tp / tp[-1]) * 100
        keep = (far > 0) & (frr > 0)
        st = STYLE[bb]
        ax.plot(norm.ppf(far[keep] / 100), norm.ppf(frr[keep] / 100), color=st['color'], ls=st['ls'],
                label=f"{DISPLAY[bb]} (EER {stats['point_estimates'][bb]['full']['eer_percentage']:.2f}%)")
        e = stats['point_estimates'][bb]['full']['eer_percentage'] / 100
        ax.plot(norm.ppf(e), norm.ppf(e), marker=st['marker'], color=st['color'], mec='white', mew=0.8, ms=6)
    g = norm.ppf(np.array(lim) / 100)
    ax.plot(g, g, color=GRID, lw=0.8, ls='-', zorder=0)
    ax.set_xticks(norm.ppf(ticks / 100), [f'{t:g}' for t in ticks])
    ax.set_yticks(norm.ppf(ticks / 100), [f'{t:g}' for t in ticks])
    ax.set_xlim(*g)
    ax.set_ylim(*g)
    ax.set_xlabel('False Acceptance Rate (%)')
    ax.set_ylabel('False Rejection Rate (%)')
    ax.legend(frameon=False, loc='upper right')
    save(fig, out_dir, 'fig_det')


def main():
    parser = argparse.ArgumentParser(description="Gambar paper dari results_paper_stats.json")
    parser.add_argument('--eval-dir', default=SCRIPT_DIR)
    parser.add_argument('--out-dir', default=os.path.join(SCRIPT_DIR, 'figures'))
    args = parser.parse_args()

    with open(os.path.join(args.eval_dir, 'results_paper_stats.json'), encoding='utf-8') as f:
        stats = json.load(f)
    if '1s' not in stats['point_estimates'][MODELS[0]]:
        sys.exit("results_paper_stats.json belum memuat kondisi 1s/3s/5s -- jalankan duration_test.py lalu paper_stats.py dulu.")

    os.makedirs(args.out_dir, exist_ok=True)
    setup_style()
    print(f"Menyimpan gambar ke {args.out_dir}:")
    fig_eer_vs_duration(stats, args.out_dir)
    fig_latency_vs_duration(stats, args.out_dir)
    fig_tradeoff(stats, args.out_dir)
    fig_det(args.eval_dir, stats, args.out_dir)
    fig_pipeline(args.out_dir)


if __name__ == '__main__':
    main()
