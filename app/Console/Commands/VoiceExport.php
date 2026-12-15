<?php

namespace App\Console\Commands;

use App\Services\VoiceCollectionService;
use App\Services\VoiceVerificationLogger;
use Illuminate\Console\Command;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Storage;

/**
 * Semua rekaman login dinilai ulang dengan ECAPA dan ResNet-34 terhadap pendaftaran semua peserta:
 * pembicara = pemilik pendaftaran -> pasangan asli (FRR), selain itu -> pasangan penipu (FAR).
 */
class VoiceExport extends Command
{
    protected $signature = 'voice:export
        {--since= : Hanya data mulai waktu ini (WIB), misalnya "2026-12-15 07:00"}
        {--until= : Hanya data sebelum waktu ini (WIB)}';

    protected $description = 'Ekspor data uji suara ke CSV dan hitung FAR/FRR ECAPA vs ResNet-34';

    private const MODELS = ['ecapa', 'resnet34'];
    private const THRESHOLDS = [70, 75];

    public function handle(): int
    {
        $rows = DB::table('voice_verification_logs')->whereNotNull('attempt_type')
            ->when($this->option('since'), fn ($q, $time) => $q->where('created_at', '>=', Carbon::parse($time)->toDateTimeString()))
            ->when($this->option('until'), fn ($q, $time) => $q->where('created_at', '<', Carbon::parse($time)->toDateTimeString()))
            ->orderBy('id')->get();
        if ($rows->isEmpty()) {
            $this->warn('Belum ada data uji.');
            return self::SUCCESS;
        }

        $stamp = now(VoiceVerificationLogger::TIMEZONE)->format('Ymd_His');
        $this->writeLog($rows, $stamp);
        $this->showScenarios($rows);

        // Pendaftaran terakhir tiap akun; akun yang hanya dipakai demo tidak ikut
        $enrollments = $rows->where('attempt_type', '!=', 'skip')->whereNotNull('enroll_path')->keyBy('user_id');
        $attempts = $rows->whereIn('attempt_type', ['genuine', 'impostor'])->whereNotNull('audio_path');

        $pairs = [];
        $summary = [];
        foreach (self::MODELS as $model) {
            try {
                $enrolled = $enrollments->map(fn ($r) => $this->embed($r->enroll_path, $model));
                $scores = ['asli' => [], 'penipu' => []];
                foreach ($attempts as $attempt) {
                    $embedding = $this->embed($attempt->audio_path, $model);
                    foreach ($enrollments as $userId => $target) {
                        $kind = $this->isSpeaker($attempt, $target) ? 'asli' : 'penipu';
                        $score = ($this->cosine($embedding, $enrolled[$userId]) + 1) / 2 * 100;
                        $scores[$kind][] = $score;
                        $pairs[] = [$model, $attempt->id, $attempt->speaker_name, $target->account_name, $kind, $this->number($score)];
                    }
                }
            } catch (\Throwable $e) {
                $this->error("Skor {$model} gagal dihitung. Pastikan start_ai.bat menyala. " . $e->getMessage());
                return self::FAILURE;
            }

            foreach (self::THRESHOLDS as $threshold) {
                $rejected = count(array_filter($scores['asli'], fn ($s) => $s < $threshold));
                $accepted = count(array_filter($scores['penipu'], fn ($s) => $s >= $threshold));
                $summary[] = [$model, str_replace('.', ',', (string) $threshold) . '%', $this->rate($rejected, count($scores['asli'])), $this->rate($accepted, count($scores['penipu']))];
            }
        }

        $this->writeCsv("skor_{$stamp}.csv", ['model', 'id_data', 'pembicara', 'dibandingkan_dengan', 'pasangan', 'skor_persen'], $pairs);

        $this->info("Peserta: {$enrollments->count()}, rekaman login: {$attempts->count()}");
        $this->line('Hanya verifikasi pembicara (tanpa anti-spoofing):');
        $this->table(['Model', 'Ambang', 'FRR', 'FAR'], $summary);
        $this->info('File CSV: ' . Storage::disk('local')->path(VoiceCollectionService::FOLDER));

        return self::SUCCESS;
    }

    /** Hasil nyata di aplikasi: anti-spoofing + verifikasi pembicara, dengan model akun masing-masing. */
    private function showScenarios($rows): void
    {
        $names = ['genuine' => 'Pemilik akun langsung', 'replay' => 'Putar rekaman pemilik akun', 'impostor' => 'Orang lain'];
        $table = [];
        foreach ($names as $type => $name) {
            foreach ($rows->where('attempt_type', $type)->where('success', 1)->groupBy('voice_model') as $model => $group) {
                $accepted = $group->where('is_match', 1)->count();
                $spoof = $group->where('rejected_reason', 'spoof_detected')->count();
                $table[] = [$name, $model, $group->count(), $accepted, $spoof, $group->count() - $accepted - $spoof,
                    $this->rate($type === 'genuine' ? $group->count() - $accepted : $accepted, $group->count())];
            }
        }
        $this->line('Hasil login di aplikasi (anti-spoofing + verifikasi pembicara):');
        $this->table(['Skenario', 'Model', 'Percobaan', 'Diterima', 'Ditolak: palsu', 'Ditolak: suara beda', 'Salah keputusan'], $table);
    }

    /** Nama sama dianggap orang yang sama, untuk peserta yang punya lebih dari satu akun. */
    private function isSpeaker(object $attempt, object $target): bool
    {
        return ($attempt->speaker_phone && $attempt->speaker_phone === $target->account_phone)
            || mb_strtolower(trim($attempt->speaker_name)) === mb_strtolower(trim($target->account_name));
    }

    private function embed(string $path, string $model): array
    {
        return Http::timeout(config('voice.timeout'))->post(config('voice.api_url') . '/enroll', [
            'audio_path' => str_replace('\\', '/', Storage::disk('local')->path($path)),
            'model' => $model,
        ])->throw()->json('voice_embedding');
    }

    private function cosine(array $a, array $b): float
    {
        $dot = $na = $nb = 0.0;
        foreach ($a as $i => $x) {
            $dot += $x * $b[$i];
            $na += $x * $x;
            $nb += $b[$i] * $b[$i];
        }

        return $dot / (sqrt($na * $nb) + 1e-10);
    }

    private function rate(int $wrong, int $total): string
    {
        return $total ? $this->number($wrong / $total * 100) . "% ({$wrong}/{$total})" : 'belum ada data';
    }

    private function number(float|string $value): string
    {
        return number_format((float) $value, 2, ',', '');
    }

    private function writeLog($rows, string $stamp): void
    {
        // Kolom ecapa_* berisi skor model yang dipakai akun itu, bukan selalu ECAPA
        $columns = [
            'id' => 'id', 'created_at' => 'waktu_wib', 'account_name' => 'akun', 'account_phone' => 'no_hp',
            'voice_model' => 'model', 'attempt_type' => 'jenis', 'speaker_name' => 'pembicara',
            'success' => 'berhasil_diproses', 'is_match' => 'diterima', 'ecapa_similarity' => 'skor_persen',
            'ecapa_threshold' => 'ambang_persen', 'aasist_bonafide' => 'aasist_asli_persen',
            'aasist_security_level' => 'zona_aasist', 'rejected_reason' => 'alasan_ditolak',
            'audio_path' => 'rekaman_login', 'enroll_path' => 'rekaman_pendaftaran',
        ];

        $this->writeCsv("log_{$stamp}.csv", array_values($columns), $rows->map(fn ($row) => array_map(fn ($c) => match (true) {
            $row->$c === null => '',
            in_array($c, ['ecapa_similarity', 'ecapa_threshold', 'aasist_bonafide']) => $this->number($row->$c),
            $c === 'account_phone' => '="' . preg_replace('/[^0-9+]/', '', $row->$c) . '"', // angka 0 di depan tidak hilang di Excel
            default => $row->$c,
        }, array_keys($columns)))->all());
    }

    /** Titik koma, desimal koma, dan BOM supaya langsung rapi di Excel berbahasa Indonesia. */
    private function writeCsv(string $name, array $headers, array $rows): void
    {
        $file = fopen('php://temp', 'r+');
        fwrite($file, "\u{FEFF}");
        foreach ([$headers, ...$rows] as $row) {
            // Nama berawalan = + - @ jangan sampai dibaca Excel sebagai rumus
            fputcsv($file, array_map(fn ($v) => preg_match('/^(=(?!"[0-9+]*"$)|[+\-@])/', (string) $v) ? "'" . $v : $v, $row), ';', '"', '');
        }
        rewind($file);

        if (!Storage::disk('local')->put(VoiceCollectionService::FOLDER . '/' . $name, stream_get_contents($file))) {
            throw new \RuntimeException("{$name} gagal ditulis");
        }
    }
}
