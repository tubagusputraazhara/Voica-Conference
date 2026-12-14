# Voica - Voice Integrated Financial Application

*[Scroll down for Indonesian version / Gulir ke bawah untuk versi Bahasa Indonesia]*

Welcome to the Voica repository. This application is a financial recording system integrated with Voice Recognition technology and Anti-Spoofing protection.

This repository is prepared specifically as *Supplementary Material* for **Conference Paper Review** purposes.

Voica runs as two parts that must both be running:

- **Laravel app** (PHP + React): the website you open in the browser.
- **AI server** (Python, FastAPI, port 8002): anti-spoofing (AASIST), speaker verification (ECAPA-TDNN / ResNet-34 / WavLM), and speech check (Whisper). Registration and voice login do not work without it.

---

## 🛠️ Prerequisites

- **PHP 8.2+** & **Composer**
- **Node.js 20.19+** & **NPM**
- **MySQL** (for example from XAMPP)
- **Python 3.11** (tested with 3.11.9)
- **FFmpeg**. On Windows, the repository already contains `ffmpeg/bin/ffmpeg.exe`. On Linux or macOS, install it with your package manager.

---

## 🚀 Installation Guide (first time only)

### 1. Clone Repository

```bash
git clone https://github.com/tubagusputraazhara/Voica-Conference.git
cd Voica-Conference
```

### 2. Install Dependencies

Laravel (PHP) and React (Node.js):

```bash
composer install
npm install
```

AI server (Python). Install both files: the second one contains the packages for ResNet-34 and WavLM.

```bash
pip install -r requirements.txt -r requirements-experiment.txt
```

### 3. Environment Configuration (.env)

```bash
cp .env.example .env
```

Then adjust these lines in `.env`:

```env
DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=voica_demo
DB_USERNAME=root
DB_PASSWORD=

VOICE_API_URL=http://127.0.0.1:8002

# Windows: absolute path to the ffmpeg.exe inside this repository
FFMPEG_PATH=C:/path/to/Voica-Conference/ffmpeg/bin/ffmpeg.exe
# Linux/macOS: leave this line out if ffmpeg is installed system-wide
```

### 4. Setup Database

Create an empty database in phpMyAdmin with the name from your `.env`, then run:

```bash
php artisan key:generate
php artisan migrate:fresh --seed
```

> ⚠️ `migrate:fresh` deletes every table. Use it only for the first installation. For later updates, run `php artisan migrate`.

### 5. Build the Frontend

```bash
npm run build
```

Run it again whenever files in `resources/js` change. For live editing, use `npm run dev` in a separate terminal instead.

---

## ▶️ Running the Application (every time)

Start the parts in this order, each in its **own terminal**:

**1. MySQL:** start it from the XAMPP Control Panel.

**2. AI server (Terminal 1):**

```bash
cd scripts
python -m uvicorn api_server:app --host 127.0.0.1 --port 8002
```

Wait until `Application startup complete.` appears (about 30–60 seconds while the models load). Use the same Python interpreter you installed the packages with. On Windows, if several Pythons are installed, call that one by its full path.

**3. Laravel (Terminal 2):**

```bash
php artisan serve
```

**4. Open** http://127.0.0.1:8000 in the browser. The microphone only works on `localhost`/`127.0.0.1` or over HTTPS.

**To stop:** press `Ctrl + C` in each terminal.

### Troubleshooting

| Message / problem | Cause | Fix |
| --- | --- | --- |
| `Connection refused. Is the Voica FastAPI server running at http://127.0.0.1:8002?` | The AI server is not running | Start step 2 above |
| A ResNet-34 account fails to log in | The AI server was started with a Python that lacks `pyannote.audio` | Start it with the Python you used in installation step 2 |
| Microphone does not ask for permission | The app is opened through a LAN IP over HTTP | Open it via `127.0.0.1` or use HTTPS |

*Thank you for reviewing this project.*

<br><br><br>

---
---

# 🇮🇩 Versi Bahasa Indonesia

Selamat datang di repositori Voica. Aplikasi ini merupakan sistem pencatatan keuangan yang terintegrasi dengan teknologi Voice Recognition (Pengenalan Suara) dan perlindungan Anti-Spoofing.

Repositori ini disiapkan khusus sebagai *Supplementary Material* untuk keperluan **Review Paper Conference**.

Voica terdiri dari dua bagian yang harus sama-sama berjalan:

- **Aplikasi Laravel** (PHP + React): website yang dibuka di browser.
- **Server AI** (Python, FastAPI, port 8002): anti-spoofing (AASIST), verifikasi pembicara (ECAPA-TDNN / ResNet-34 / WavLM), dan pengecekan ucapan (Whisper). Tanpa server ini, pendaftaran dan login suara tidak bisa dipakai.

---

## 🛠️ Persyaratan Sistem

- **PHP 8.2+** & **Composer**
- **Node.js 20.19+** & **NPM**
- **MySQL** (misalnya dari XAMPP)
- **Python 3.11** (diuji dengan 3.11.9)
- **FFmpeg**. Di Windows, repositori ini sudah berisi `ffmpeg/bin/ffmpeg.exe`. Di Linux atau macOS, pasang lewat package manager.

---

## 🚀 Panduan Instalasi (sekali saja)

### 1. Kloning Repositori

```bash
git clone https://github.com/tubagusputraazhara/Voica-Conference.git
cd Voica-Conference
```

### 2. Instalasi Dependensi

Laravel (PHP) dan React (Node.js):

```bash
composer install
npm install
```

Server AI (Python). Pasang kedua file; file kedua berisi paket untuk ResNet-34 dan WavLM.

```bash
pip install -r requirements.txt -r requirements-experiment.txt
```

### 3. Pengaturan Konfigurasi Lingkungan (.env)

```bash
cp .env.example .env
```

Lalu sesuaikan baris berikut di `.env`:

```env
DB_CONNECTION=mysql
DB_HOST=127.0.0.1
DB_PORT=3306
DB_DATABASE=voica_demo
DB_USERNAME=root
DB_PASSWORD=

VOICE_API_URL=http://127.0.0.1:8002

# Windows: path lengkap ke ffmpeg.exe di dalam repositori ini
FFMPEG_PATH=C:/path/ke/Voica-Conference/ffmpeg/bin/ffmpeg.exe
# Linux/macOS: tidak perlu ditulis kalau ffmpeg sudah terpasang di sistem
```

### 4. Menyiapkan Database

Buat database kosong di phpMyAdmin sesuai nama di `.env`, lalu jalankan:

```bash
php artisan key:generate
php artisan migrate:fresh --seed
```

> ⚠️ `migrate:fresh` menghapus semua tabel. Pakai hanya saat instalasi pertama. Untuk pembaruan berikutnya, jalankan `php artisan migrate`.

### 5. Build Frontend

```bash
npm run build
```

Jalankan ulang setiap kali file di `resources/js` berubah. Untuk mode pengembangan (perubahan langsung terlihat), jalankan `npm run dev` di terminal terpisah.

---

## ▶️ Menjalankan Aplikasi (setiap kali dipakai)

Nyalakan dengan urutan berikut, masing-masing di **terminal sendiri**:

**1. MySQL:** klik Start di XAMPP Control Panel.

**2. Server AI (Terminal 1):**

```bash
cd scripts
python -m uvicorn api_server:app --host 127.0.0.1 --port 8002
```

Tunggu sampai muncul `Application startup complete.` (sekitar 30–60 detik karena model sedang dimuat). Pakai Python yang sama dengan yang dipakai saat instalasi paket. Di Windows, kalau ada beberapa Python terpasang, panggil Python itu dengan path lengkapnya.

**3. Laravel (Terminal 2):**

```bash
php artisan serve
```

**4. Buka** http://127.0.0.1:8000 di browser. Mikrofon hanya bisa dipakai lewat `localhost`/`127.0.0.1` atau HTTPS.

**Cara mematikan:** tekan `Ctrl + C` di setiap terminal.

### Mengatasi Masalah

| Pesan / masalah | Penyebab | Solusi |
| --- | --- | --- |
| `Connection refused. Is the Voica FastAPI server running at http://127.0.0.1:8002?` | Server AI belum dinyalakan | Jalankan langkah 2 di atas |
| Akun ResNet-34 gagal login | Server AI dinyalakan dengan Python yang tidak punya `pyannote.audio` | Nyalakan dengan Python yang dipakai di langkah instalasi 2 |
| Browser tidak meminta izin mikrofon | Aplikasi dibuka lewat IP LAN tanpa HTTPS | Buka lewat `127.0.0.1` atau pakai HTTPS |

*Terima kasih telah meninjau proyek ini.*
