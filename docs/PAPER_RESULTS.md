# Hasil Eksperimen Paper ICETISI 2026: Rangkuman Lengkap

**Judul sementara:** *Performance Evaluation of Deep Learning Architectures for Speaker Verification in Real-Time Applications: Balancing Accuracy, Latency, and Audio Duration Constraints*

Dokumen ini berisi semua angka, pengaturan, dan temuan yang dibutuhkan untuk menulis paper. Isinya disusun mengikuti struktur draf dari dosen. Semua angka **final**: dihasilkan dari run lengkap pada 3 November 2026, dan Test 1 sudah dijalankan dua kali dengan hasil yang identik.

> **Untuk Claude (claude.ai) yang membantu menulis paper:** pakai hanya angka di dokumen ini. Jangan mengarang angka, sitasi, atau hasil yang tidak ada di sini. Referensi IEEE akan diberikan oleh user. Gambar ada di folder `scripts/eval/figures/` (PNG dan PDF) dan akan diunggah terpisah.

---

## 1. Temuan utama (ringkas)

1. **ECAPA-TDNN dan ResNet-34 sama-sama akurat. Perbedaan EER keduanya tidak signifikan** di semua durasi (uji bootstrap berpasangan, p ≥ 0,20). EER pada durasi penuh: ECAPA-TDNN 3,00%, ResNet-34 2,33%.
2. **WavLM-Base-SV paling berat dan juga paling tidak akurat.** EER-nya 5,73%, signifikan lebih buruk dari kedua model lain (p ≤ 0,004). Latency-nya 2,9 sampai 4,2 kali lebih lambat, RAM puncaknya 1,8 sampai 2,6 kali lebih besar, dan file bobotnya 4,9 sampai 15 kali lebih besar. **Hipotesis bahwa WavLM punya akurasi terbaik tidak terbukti.**
3. **Audio 1 detik merusak semua model** (EER 17–26%). Mulai 3 detik, performa sudah hampir sama dengan durasi penuh. Rekomendasi praktisnya: frasa verifikasi minimal 3 detik.
4. **Ketiga model berjalan real-time di CPU** (RTF 0,04–0,20, jauh di bawah 1). ECAPA-TDNN punya latency rata-rata tercepat di audio 3 dan 5 detik serta RAM terkecil. ResNet-34 punya file terkecil dan latency paling stabil.
5. **Temuan deployment:** checkpoint ECAPA-TDNN resmi SpeechBrain berisi 0,35% bobot *denormal*. Di CPU, tanpa *flush-denormal* (FTZ/DAZ), ECAPA menjadi 4 sampai 7 kali lebih lambat. Saat flush diaktifkan, embedding yang dihasilkan tidak berubah (cosine 1,0000).
6. **Threshold harus dikalibrasi per model.** Threshold flat 70% (cosine 0,4) meloloskan 94,6% penipu pada WavLM, karena skor WavLM terkumpul di angka tinggi (rata-rata cosine antar-orang berbeda 0,66).

---

## 2. Penyesuaian terhadap susunan draf dosen (WAJIB dibaca)

| Di susunan dosen | Kondisi sebenarnya |
|---|---|
| "hasil tes **3.160 pairs**" | Dataset final memakai **19.900 pasangan uji** (300 pasangan orang sama, 19.600 orang berbeda). Angka 3.160 berasal dari dataset lama yang tidak dipakai. |
| Dataset "VoxCeleb / dataset lokal" | **EchoFake bonafide = Common Voice 17.0 bahasa Inggris** (rekaman relawan lewat browser/HP). Alasannya: uji durasi 5 detik butuh klip ≥5 detik, dan dataset uji tim (subset ASVspoof 2021) mediannya hanya 2,9 detik. Ketiga model pretrained dilatih dengan VoxCeleb/LibriSpeech, jadi data uji ini tidak pernah mereka lihat. |
| "GPU yang dipakai" | **Semua pengukuran di CPU** (tanpa GPU). Alasannya: server hosting aplikasi Voica juga CPU. VRAM tidak diukur (N/A). |
| "1 detik, 3 detik, dan 5 detik (Full)" | 5 detik dan full **dilaporkan terpisah**. Full = klip utuh (median 5,9 detik, rentang 5,0–9,7). Hasil 5 detik dan full hampir sama. |
| 4.2: "jelaskan kenapa WavLM atau ECAPA lebih tahan banting dibanding ResNet di 1 detik" | **Data menunjukkan sebaliknya.** ResNet-34 justru paling tahan di 1 detik (EER 17,00%). ResNet-34 signifikan lebih baik dari WavLM (p = 0,004), tapi tidak signifikan dibanding ECAPA (20,00%, p = 0,20). WavLM paling rapuh (26,33%). Pembahasan harus mengikuti data. |
| Contoh CI "6,50% ± 0,32%" | CI sebenarnya **lebar** (misalnya ECAPA 3,00% [0,74–7,86]). Penyebabnya, bootstrap dilakukan per pembicara (unit = 50 pembicara), yang merupakan cara yang benar karena pasangan uji dari pembicara yang sama tidak independen. CI sempit ±0,3% hanya muncul kalau pasangan di-resample seolah independen, dan itu menyesatkan. |
| Hipotesis "WavLM EER paling bagus" | Tidak terbukti (lihat temuan 2). Hipotesis "ECAPA sweet spot" didukung. Hipotesis "ResNet ukuran kecil dan cepat" didukung, dan akurasinya ternyata setara terbaik. |
| 3.1 flowchart | Belum dibuat. Perlu digambar manual (lihat bagian 3.1 untuk isinya). |
| 2.5 tabel paper terdahulu | Butuh referensi asli dari user. Jangan mengarang paper atau angka. |

---

## 3. Methodology

### 3.1 Pipeline sistem (isi flowchart)
`Raw audio (16 kHz mono)` → `Preprocessing (bawaan tiap model)` → `Speaker embedding model` → `Cosine similarity terhadap embedding enrollment` → `Keputusan: terima jika skor ≥ threshold`.

- **Preprocessing per model:**
  - ECAPA-TDNN: 80-dim Fbank SpeechBrain + normalisasi mean per kalimat.
  - ResNet-34: Fbank di dalam model WeSpeaker/pyannote.
  - WavLM: waveform mentah dinormalisasi oleh feature extractor, lalu CNN encoder dan Transformer.
- **Di aplikasi Voica:** embedding enrollment dihitung sekali saat pendaftaran dan disimpan. Jadi verifikasi = 1 ekstraksi embedding + 1 cosine. Ada juga lapisan anti-spoofing AASIST sebelum verifikasi pembicara, tapi itu **di luar cakupan** eksperimen ini.
- **Skor:** cosine mentah [-1, 1]. Skala persen di aplikasi: (cos + 1) / 2 × 100.

### 3.2 Arsitektur model (semuanya dalam bentuk resmi, tanpa fine-tuning)

| | ECAPA-TDNN | ResNet-34 | WavLM-Base-SV |
|---|---|---|---|
| Keluarga | 1D-CNN/TDNN + SE-Res2Block + attentive statistics pooling | 2D-CNN residual pada spektrogram | Transformer self-supervised + x-vector head |
| Checkpoint | `speechbrain/spkrec-ecapa-voxceleb` | `pyannote/wespeaker-voxceleb-resnet34-LM` | `microsoft/wavlm-base-sv` |
| Library | SpeechBrain 0.5.15 | pyannote.audio 4.0.7 (WeSpeaker) | Transformers 5.17.0 |
| Data latih (dari model card, cek ulang saat menulis referensi) | VoxCeleb1+2 | VoxCeleb2 (+ large-margin fine-tuning) | Pre-train LibriSpeech 960 jam, fine-tune VoxCeleb1 |
| Parameter | 20.767.552 (20,8 M) | 6.634.336 (6,6 M) | 101.112.153 (101,1 M) |
| Ukuran file bobot | 79,5 MB | 25,4 MB | 385,8 MB |
| Dimensi embedding | 192 | 256 | 512 |

(1 MB = 1024² byte. Ukuran berbasis parameter fp32: 79,2 / 25,3 / 385,7 MB.)

Alasan pemilihan: ketiganya mewakili tiga keluarga arsitektur utama, yaitu 1D-CNN/TDNN, 2D-CNN, dan Transformer/SSL. Ketiganya dipakai dalam bentuk resmi dengan preprocessing bawaan masing-masing, supaya perbandingannya apple-to-apple.

### 3.3 Dataset
- **Sumber:** klip *bonafide* EchoFake (Zhang dkk., ICASSP 2026). Isinya rekaman Common Voice 17.0 bahasa Inggris yang dibuat relawan lewat browser/HP masing-masing. Lisensi MIT (audio asli CC0). Diambil dari split eval (closed set + open set).
- **Seleksi:** hening di awal/akhir dibuang (energi −40 dB relatif terhadap frame terkeras, margin 0,1 detik). Klip yang dipakai hanya yang suaranya ≥5 detik setelah trim. Dari situ dipilih acak 50 pembicara × 4 klip (seed 2026), dan satu klip Common Voice hanya boleh dipakai sekali.
- **Ukuran:** 200 klip, 50 pembicara, total 20,6 menit suara (22,7 menit sebelum trim). Durasi per klip 6,17 ± 1,01 detik (min 5,00, median 5,87, maks 9,66). 26 klip dari closed set, 174 dari open set.
- **Pasangan uji:** semua kombinasi pasangan = **19.900 trial** (300 target, 19.600 non-target).

### 3.4 Experimental setup
- **Hardware:** Intel Core i5-13450HX (10 core / 16 thread), RAM 31,7 GB, **tanpa GPU** (PyTorch versi CPU).
- **Software:** Windows 11 (build 26300), Python 3.11.9, PyTorch 2.12.1+cpu (10 thread), torchaudio 2.11.0, SpeechBrain 0.5.15, pyannote.audio 4.0.7, Transformers 5.17.0, NumPy 2.4.6, SciPy 1.17.1.
- **Flush-denormal (FTZ/DAZ)** diaktifkan untuk ketiga model di pengukuran latency (`torch.set_flush_denormal(True)`). Angka tanpa flush juga dilaporkan.
- **Metrik:**
  - **EER**, dihitung dengan menyapu semua threshold unik. Threshold optimal = threshold EER, dilaporkan dalam cosine mentah.
  - **minDCF** ternormalisasi (C_miss = C_fa = 1, P_target = 0,01 dan 0,05).
  - **95% CI** dengan bootstrap per pembicara: 1.000 replikasi, 50 pembicara di-resample dengan pengembalian, bobot trial = m_a × m_b, interval persentil 2,5–97,5. **Uji beda berpasangan** memakai replikasi yang sama untuk semua model; beda dianggap signifikan kalau CI selisih tidak memuat 0.
  - **Latency:** rata-rata ± std dari 30 run setelah 3 run pemanasan, mencakup baca file, preprocessing, dan inferensi. Latency per pasang = 2 × latency per embedding.
  - **RTF** = waktu inferensi 1 embedding / durasi audio.
  - **RAM puncak** = puncak working set proses dikurangi memori sebelum model dimuat. Angka ini mencakup library model, bobot, dan aktivasi saat inferensi. Tiap model diukur di proses terpisah.
- **Protokol uji durasi (Test 1):** enrollment = klip utuh (file pertama dalam pasangan), suara uji = N detik pertama dari klip kedua (N = 1, 3, 5). Ini sesuai skenario aplikasi: daftar dengan rekaman panjang, verifikasi dengan frasa pendek.

---

## 4. Result and Discussion

### 4.1 Baseline performance & validasi statistik (durasi penuh)

**Tabel 1. Performa verifikasi pada durasi penuh (19.900 trial)**

| Model | EER (%) [95% CI] | minDCF (P=0,01) [95% CI] | minDCF (P=0,05) [95% CI] | Threshold optimal (cosine) | FA / FR @EER |
|---|---|---|---|---|---|
| ECAPA-TDNN | 3,00 [0,74–7,86] | 0,700 [0,124–0,967] | 0,210 [0,062–0,469] | 0,3123 | 588 / 9 |
| ResNet-34 | **2,33** [0,56–7,84] | **0,557** [0,076–0,839] | **0,173** [0,039–0,421] | 0,3369 | 457 / 7 |
| WavLM-Base-SV | 5,73 [3,44–9,87] | 0,818 [0,542–0,942] | 0,518 [0,329–0,681] | 0,8899 | 1.137 / 17 |

**Tabel 2. Uji beda EER berpasangan (selisih A − B, poin persentase, bootstrap per pembicara)**

| Perbandingan | Full | 1 s | 3 s | 5 s |
|---|---|---|---|---|
| ECAPA − ResNet-34 | +0,67 [−0,60; +1,83], p = 0,56 | +3,00 [−1,85; +10,69], p = 0,20 | +0,67 [−1,67; +2,72], p = 0,58 | +0,34 [−0,81; +2,55], p = 0,50 |
| ECAPA − WavLM | **−2,73** [−6,01; −0,86], p = 0,004 | −6,33 [−12,61; +0,72], p = 0,07 | **−4,66** [−8,68; −1,85], p = 0,006 | **−3,65** [−6,11; −0,85], p = 0,018 |
| ResNet-34 − WavLM | **−3,40** [−6,62; −1,03], p = 0,002 | **−9,33** [−16,00; −3,53], p = 0,004 | **−5,33** [−9,33; −2,17], p < 0,001 | **−3,98** [−6,58; −1,60], p < 0,001 |

Tebal = signifikan (CI selisih tidak memuat 0).

**Poin pembahasan:**
- ECAPA-TDNN dan ResNet-34 **setara secara statistik**. WavLM signifikan lebih buruk di semua kondisi, kecuali ECAPA vs WavLM di 1 detik (p = 0,07).
- **Skala threshold berbeda jauh antar model:** ECAPA 0,31, ResNet 0,34, WavLM 0,89. Ini menunjukkan threshold tidak bisa dipindahkan dari satu model ke model lain.
- **minDCF tinggi di P = 0,01 untuk semua model**, karena dengan 300 target trial, wilayah FAR sangat rendah hanya didukung sedikit data. Urutan model tetap konsisten dengan EER.
- **Kurva DET** (gambar `fig_det`) memperlihatkan ResNet-34 di bawah ECAPA pada wilayah FAR rendah, dan WavLM di atas keduanya di hampir seluruh rentang.

### 4.2 Robustness terhadap durasi pendek

**Tabel 3. EER (%) [95% CI] per durasi suara uji (enrollment utuh)**

| Model | 1 s | 3 s | 5 s | Full (median 5,9 s) |
|---|---|---|---|---|
| ECAPA-TDNN | 20,00 [12,22–31,33] | 3,67 [1,18–8,34] | 2,67 [0,75–8,34] | 3,00 [0,74–7,86] |
| ResNet-34 | **17,00** [9,76–24,12] | **3,00** [1,01–7,41] | **2,33** [0,66–6,52] | **2,33** [0,56–7,84] |
| WavLM-Base-SV | 26,33 [18,96–35,15] | 8,33 [5,25–12,93] | 6,31 [3,64–10,53] | 5,73 [3,44–9,87] |

**Tabel 4. Data pendukung per durasi**

| Model | Durasi | Threshold EER (cosine) | FRR / FAR (%) dengan threshold durasi penuh | Rata-rata cosine target / non-target | minDCF (0,01) |
|---|---|---|---|---|---|
| ECAPA-TDNN | 1 s | 0,1356 | 47,67 / 0,79 | 0,306 / 0,069 | 0,808 |
| | 3 s | 0,2780 | 4,67 / 2,42 | 0,563 / 0,089 | 0,764 |
| | 5 s | 0,3174 | 2,67 / 2,82 | 0,621 / 0,096 | 0,713 |
| | full | 0,3123 | (3,00 / 3,00) | 0,633 / 0,098 | 0,700 |
| ResNet-34 | 1 s | 0,1451 | 40,00 / 0,66 | 0,355 / 0,066 | 0,734 |
| | 3 s | 0,3036 | 4,00 / 1,97 | 0,603 / 0,087 | 0,557 |
| | 5 s | 0,3320 | 2,67 / 2,19 | 0,654 / 0,091 | 0,565 |
| | full | 0,3369 | (2,33 / 2,33) | 0,663 / 0,093 | 0,557 |
| WavLM-Base-SV | 1 s | 0,6958 | 81,33 / 1,06 | 0,751 / 0,573 | 0,997 |
| | 3 s | 0,8609 | 16,00 / 4,39 | 0,921 / 0,643 | 0,879 |
| | 5 s | 0,8848 | 7,67 / 5,61 | 0,938 / 0,654 | 0,835 |
| | full | 0,8899 | (5,73 / 5,73) | 0,942 / 0,658 | 0,818 |

**Poin pembahasan:**
- **Semua model "patah" di 1 detik.** EER-nya naik 3 sampai 6 kali dibanding 3 detik (ECAPA 5,4×, ResNet 5,7×, WavLM 3,2×). Dari 3 detik ke 5 detik/full perubahannya kecil, jadi ada titik jenuh di sekitar 3 detik.
- **ResNet-34 paling tahan di 1 detik.** Selisihnya terhadap WavLM signifikan, tapi terhadap ECAPA tidak signifikan.
- **Penjelasan yang konsisten dengan data:**
  - Skor target turun jauh di 1 detik. Contohnya ECAPA, rata-rata cosine target turun dari 0,63 ke 0,31, sedangkan skor non-target nyaris tetap (0,10 → 0,07). Jadi informasi identitas dalam 1 detik tidak cukup untuk memisahkan pembicara.
  - WavLM paling rapuh: jarak antara skor target dan non-target paling sempit (0,75 vs 0,57 di 1 detik).
- **Implikasi deployment:** kalau threshold dikalibrasi dengan audio panjang lalu pengguna bicara 1 detik, pengguna asli yang ditolak menjadi 40–81%. Threshold perlu dikalibrasi sesuai panjang frasa yang diharapkan, atau frasa dibuat minimal 3 detik.
- **Gambar:** `fig_eer_vs_duration` (garis EER per durasi + error bar 95% CI).

### 4.3 Efisiensi real-time & overhead komputasi (CPU, flush-denormal aktif)

**Tabel 5. Latency dan RTF**

| Model | Audio | Latency/embedding (ms, mean ± std) | Latency/pasang (ms) | RTF | RAM puncak (MB) |
|---|---|---|---|---|---|
| ECAPA-TDNN | 1 s | 68,6 ± 27,8 | 137,3 | 0,069 | 275,9 |
| | 3 s | **115,4** ± 41,4 | **230,8** | **0,038** | **276,6** |
| | 5 s | **185,1** ± 43,0 | **370,1** | **0,037** | **290,1** |
| ResNet-34 | 1 s | 69,2 ± 7,9 | 138,3 | 0,069 | 381,3 |
| | 3 s | 141,5 ± 6,5 | 283,0 | 0,047 | 386,4 |
| | 5 s | 219,8 ± 13,1 | 439,6 | 0,044 | 390,3 |
| WavLM-Base-SV | 1 s | 203,5 ± 15,4 | 407,0 | 0,203 | 673,3 |
| | 3 s | 484,0 ± 9,4 | 968,1 | 0,161 | 695,1 |
| | 5 s | 775,3 ± 21,3 | 1.550,6 | 0,155 | 741,3 |

**Tabel 6. Model footprint:** lihat tabel di bagian 3.2 (parameter, ukuran file, dimensi embedding).

**Tabel 7. Pengaruh flush-denormal pada ECAPA-TDNN (latency per embedding, ms)**

| | 1 s | 3 s | 5 s |
|---|---|---|---|
| Tanpa flush | 299,6 (RTF 0,300) | 828,7 (RTF 0,276) | 1.338,1 (RTF 0,268) |
| Dengan flush | 68,6 (RTF 0,069) | 115,4 (RTF 0,038) | 185,1 (RTF 0,037) |
| Percepatan | 4,4× | 7,2× | 7,2× |

ResNet-34 dan WavLM tidak terpengaruh oleh flush (selisihnya di bawah 6% dan arahnya tidak konsisten, jadi masih dalam batas noise). Bobot denormal (|w| < 1,18×10⁻³⁸) ada di 0,3535% parameter ECAPA, baik pada checkpoint resmi maupun versi fine-tuned. Embedding sebelum dan sesudah flush identik (cosine 1,0000).

**Poin pembahasan:**
- **Semua model real-time** (RTF < 1). Paling lambat adalah WavLM di audio 5 detik, dengan RTF 0,155.
- **ECAPA-TDNN:** latency rata-rata tercepat di 3 dan 5 detik dan RAM terkecil, tapi variasi latency-nya paling besar (±28–43 ms). Di 1 detik, ECAPA dan ResNet setara.
- **ResNet-34:** file terkecil (25,4 MB, 15 kali lebih kecil dari WavLM) dan latency paling stabil (±6,5–13 ms).
- **WavLM:** latency 2,9 sampai 4,2 kali dan RAM sekitar 2,5 kali dibanding ECAPA (vs ResNet: latency 2,9 sampai 3,5 kali, RAM sekitar 1,8 kali).
- **Latency per pasang** = 2 × embedding, sesuai definisi dosen. Di aplikasi, embedding enrollment sudah tersimpan, jadi latency verifikasi yang dirasakan pengguna ≈ latency 1 embedding.
- **Temuan denormal** adalah pelajaran praktis untuk deployment CPU. Model dengan FLOPs rendah bisa tampak lambat karena masalah numerik, bukan karena arsitekturnya.
- **Gambar:** `fig_latency_vs_duration`.

### 4.4 Analisis kesalahan (durasi penuh, threshold EER)

- **Jumlah kesalahan:**
  - ECAPA-TDNN: 588 FA dan 9 FR.
  - ResNet-34: 457 FA dan 7 FR.
  - WavLM: 1.137 FA dan 17 FR.
- **Kesalahan yang sama di ketiga model:** 204 FA dan 6 FR.
- **Korelasi skor target antar model:** ECAPA–ResNet 0,848, ECAPA–WavLM 0,589, ResNet–WavLM 0,632. Dua model CNN berbasis Fbank "melihat" suara dengan cara yang mirip, sedangkan WavLM berbeda.
- **False rejection terkonsentrasi.** FR ECAPA hanya berasal dari 4 pembicara, ResNet 3, dan WavLM 8. Keenam FR yang sama di ketiga model berasal dari **2 pembicara**, masing-masing karena **satu klip pencilan** yang ditolak terhadap 3 klip lain milik pembicara yang sama:

  | Pembicara (Common Voice client) | Klip pencilan | File Common Voice | Cosine vs 3 klip lain (ECAPA / ResNet / WavLM) |
  |---|---|---|---|
  | acefbb332db5ce3a | asli_EF_oe_O_00542 | common_voice_en_27082755.mp3 | 0,08–0,22 / 0,08–0,16 / 0,69–0,76 |
  | bd4015d2bc530d42 | asli_EF_oe_O_02707 | common_voice_en_38358931.mp3 | 0,09–0,14 / 0,10–0,23 / 0,74–0,75 |

  Untuk ECAPA dan ResNet, skornya setara dengan skor orang berbeda (rata-rata non-target sekitar 0,09–0,10). **Dugaan:** klip itu direkam orang lain dengan akun/perangkat Common Voice yang sama (*label noise*), atau kondisi rekamannya sangat berbeda. **Harus diverifikasi dengan mendengarkan klipnya** sebelum ditulis sebagai kesimpulan. Kalau benar label noise, kesalahan model yang sebenarnya lebih kecil dari yang dilaporkan.
- **Daftar 10 FA terparah dan 10 FR terparah per model** ada di `scripts/eval/error_analysis.csv`, lengkap dengan nama file, klip Common Voice, durasi, level RMS, dan estimasi SNR kasar. Penjelasan kualitatif (misalnya nada suara mirip, aksen, atau perangkat) **hanya boleh ditulis setelah klipnya didengar.**
- **Estimasi SNR kasar tidak menjelaskan FR.** Rata-rata semua file 42,9 dB, sedangkan file yang terlibat FR bersama 66,0 dB. Salah satu pembicara rekamannya sangat bersih karena hening digitalnya tinggi. Jadi tidak ada bukti bahwa noise latar menjadi penyebab utama.

### 4.5 Trade-off & rekomendasi deployment

**Pareto frontier (EER vs latency per pasang, gambar `fig_tradeoff`):**
- **1 detik:** ECAPA (137 ms; 20,00%) dan ResNet (138 ms; 17,00%) sama-sama di frontier. Latency-nya praktis sama, jadi ResNet unggul tipis.
- **3 dan 5 detik:** ECAPA (tercepat) dan ResNet (EER terendah) sama-sama di frontier.
- **WavLM didominasi di semua durasi:** lebih lambat sekaligus kurang akurat.

**Rekomendasi untuk aplikasi Voica (verifikasi real-time di server CPU):**
1. Pakai **ECAPA-TDNN atau ResNet-34**. Akurasinya setara secara statistik, jadi pilihan ditentukan oleh kendala deployment:
   - **ECAPA-TDNN** kalau RAM dan latency rata-rata yang diutamakan. **Wajib** mengaktifkan flush-denormal di CPU.
   - **ResNet-34** kalau ukuran model (perangkat edge/mobile) dan latency yang stabil yang diutamakan.
2. **WavLM-Base-SV tidak direkomendasikan** untuk real-time di CPU.
3. Frasa verifikasi **minimal 3 detik**.
4. Threshold **dikalibrasi per model dan per panjang frasa**. Jangan memakai threshold flat seperti 70%.

**Tabel tambahan, kenapa threshold flat tidak adil (threshold 70% = cosine 0,4, durasi penuh):**

| Model | FAR (%) | FRR (%) |
|---|---|---|
| ECAPA-TDNN | 1,15 | 5,00 |
| ResNet-34 | 1,22 | 4,00 |
| WavLM-Base-SV | **94,60** | 0,00 |

---

## 5. Keterbatasan (tulis di paper)
- Data berbahasa Inggris (Common Voice), sedangkan pengguna Voica berbahasa Indonesia. Tidak ada dataset publik bahasa Indonesia dengan label pembicara dan durasi ≥5 detik yang bisa diunduh bebas.
- 50 pembicara dan 300 target trial, sehingga CI-nya lebar.
- Pengukuran hanya di satu mesin CPU. GPU, VRAM, dan perangkat mobile tidak diukur.
- Model dipakai apa adanya, tanpa adaptasi domain. Fine-tuning berpotensi mengubah urutan model.
- Kemungkinan *label noise* di Common Voice (lihat 4.4).
- Lapisan anti-spoofing (AASIST) dan STT di aplikasi tidak termasuk dalam evaluasi ini.

---

## 6. Lampiran

### 6.1 ECAPA-TDNN versi aplikasi Voica (bukan bagian tabel utama)
Aplikasi Voica memakai ECAPA-TDNN yang di-fine-tune dengan data Indonesia (dataset Kaggle *Indonesian Speech with Accents*), dengan fitur log-mel torchaudio tanpa normalisasi. Pada dataset dan pasangan uji yang sama, hasilnya:

- EER **6,33%** (threshold cosine 0,2815), minDCF 0,607 (P = 0,01) dan 0,281 (P = 0,05).
- EER 1 / 3 / 5 detik: 23,67 / 7,67 / 6,33%.

Untuk klip yang sama, embedding-nya hanya ber-cosine 0,48 dengan embedding ECAPA resmi. Karena itu tabel utama memakai ECAPA resmi, supaya yang dibandingkan adalah arsitekturnya, bukan pilihan implementasi. Angka ini boleh disebut sebagai catatan bahwa implementasi dan fine-tuning bisa mengubah hasil secara besar.

### 6.2 Gambar (`scripts/eval/figures/`, PNG 300 dpi + PDF vektor)
| File | Untuk bagian | Isi |
|---|---|---|
| `fig_det` | 4.1 | Kurva DET (FAR vs FRR, skala probit), durasi penuh, titik EER ditandai |
| `fig_eer_vs_duration` | 4.2 | EER per durasi suara uji, error bar 95% CI |
| `fig_latency_vs_duration` | 4.3 | Latency per embedding (mean ± std) vs durasi audio |
| `fig_tradeoff` | 4.5 | EER vs latency per pasang (panel 1/3/5 s); penanda penuh = Pareto-optimal |

Lebar gambar: satu kolom IEEE (3,5 inci). Pengecualian `fig_tradeoff`, yang memakai dua kolom (7,16 inci). Warna sudah lolos validasi buta warna, dan tiap model juga dibedakan dengan bentuk penanda dan gaya garis supaya tetap terbaca saat dicetak hitam-putih.

### 6.3 File hasil & reproduksi (`scripts/eval/`)
| File | Isi |
|---|---|
| `results_<model>.json` | Test 3: EER, threshold, confusion matrix (`ecapa_official`, `resnet34`, `wavlm`; `ecapa` = versi aplikasi) |
| `results_duration_<model>.json` | Test 1: EER, threshold, FAR/FRR per durasi |
| `results_resource_benchmark_{1,3,5}s[_flush][_ecapa_official].json` | Test 2: latency, RAM, ukuran model |
| `results_paper_stats.json` | minDCF, bootstrap CI, uji berpasangan, RTF, analisis kesalahan |
| `results_operating_points.json` | FRR pada FAR 1% dan 0,1% (+95% CI) dan p-value Holm (revisi 8 Nov) |
| `error_analysis.csv` | 10 FA dan 10 FR terparah per model |

Perintah (Python yang punya pyannote.audio dan transformers; di laptop ini Python Microsoft Store):
```
python scripts/eval/prepare_echofake_subset.py --source <folder aasist_publik_siap>
python scripts/eval/benchmark_resource.py --backbone all --flush-denormal --audio datasets/speaker_eval_echofake/benchmark/bench_3s.flac
python scripts/eval/extract_embeddings.py --dataset datasets/speaker_eval_echofake --backbone ecapa_official   (ulangi untuk resnet34, wavlm)
python scripts/eval/compute_eer.py --embeddings scripts/eval/embeddings_ecapa_official.json                  (ulangi per model)
python scripts/eval/duration_test.py --backbone ecapa_official                                                (ulangi per model)
python scripts/eval/paper_stats.py --bootstrap 1000
python scripts/eval/paper_figures.py
python scripts/eval/operating_points.py
```

---

## 7. Revisi 8 November 2026 (masukan reviewer)

**Judul baru:** *Pretrained Speaker Verification Models for Real-Time CPU Deployment: Accuracy, Latency, and Short-Utterance Robustness*

**Sudut pandang baru:** paper ini adalah *practical deployment study of public checkpoints*, bukan perbandingan arsitektur. Ketiga checkpoint dilatih dengan data berbeda (ECAPA: VoxCeleb1+2, ResNet-34: VoxCeleb2, WavLM-Base-SV: LibriSpeech lalu VoxCeleb1), jadi hasilnya menggambarkan checkpoint sebagaimana dirilis.

**Angka baru** (dari embedding yang sama, tanpa ekstraksi atau benchmark ulang; `scripts/eval/operating_points.py`):

| Model | FRR @ FAR 1% [95% CI] | threshold cos | FRR @ FAR 0,1% [95% CI] | threshold cos |
|---|---|---|---|---|
| ECAPA-TDNN | 5,00 [0,61–58,89] | 0,4116 | 78,33 [6,29–93,95] | 0,7385 |
| ResNet-34 | 4,67 [0,26–35,19] | 0,4231 | 54,33 [3,10–78,43] | 0,6957 |
| WavLM-Base-SV | 34,67 [16,50–52,67] | 0,9385 | 72,67 [48,09–88,85] | 0,9649 |

FAR 0,1% dari 19.600 trial non-target hanya sekitar 20 penipu, sehingga CI-nya sangat lebar.

**p-value Holm (12 uji EER):** cara hitung p = 2 × min(fraksi replikasi dengan selisih ≤ 0, fraksi dengan selisih ≥ 0). Setelah koreksi Holm, yang tetap signifikan adalah ResNet−WavLM di semua kondisi (0,012–0,036) dan ECAPA−WavLM di full (0,036) dan 3 s (0,042). **ECAPA−WavLM 5 s (0,108) dan 1 s (0,360) tidak lagi signifikan.** ECAPA−ResNet tidak signifikan di semua kondisi.

**Perubahan isi paper:** Fig. 2 (DET), Fig. 4 (latency), dan Table VII (denormal) dihapus untuk memenuhi batas 6 halaman. Isinya dipindah ke kolom FRR@FAR di Table III dan ke teks. Kalimat cosine 0,48 juga dihapus. Mapping 70% (= (1 + cos)/2 pada cosine 0,4) dan definisi T_proc pada RTF sekarang dijelaskan di teks.

**Koreksi:** EchoFake [22] ternyata **sudah terbit di ICASSP 2026** (DOI 10.1109/ICASSP55912.2026.11464778, pp. 15502–15506). Info sebelumnya bahwa EchoFake baru berupa preprint arXiv keliru.
