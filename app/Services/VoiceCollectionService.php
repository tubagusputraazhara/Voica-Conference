<?php

namespace App\Services;

use App\Models\User;
use Illuminate\Support\Facades\Log;
use Illuminate\Support\Facades\Storage;

/**
 * Mode pengumpulan data uji (VOICE_COLLECT=true), sepenuhnya di belakang layar.
 *
 * Setiap login suara dicatat sebagai suara pemilik nomor telepon itu, kecuali nomornya diberi
 * akhiran huruf (lihat SUFFIXES), misalnya 08123456789r. Rekamannya disimpan
 * di storage/app/private/voice_collection (tidak masuk Git). Kalau yang berbicara ternyata
 * orang lain atau rekaman, labelnya dibetulkan dengan: php artisan voice:label
 */
class VoiceCollectionService
{
    public const FOLDER = 'voice_collection';

    /** Huruf di belakang nomor telepon => jenis percobaan */
    private const SUFFIXES = ['r' => 'replay', 'x' => 'impostor', 'd' => 'skip']; // rekaman, orang lain, demo

    /** @return array{0: string, 1: string} [nomor tanpa akhiran, jenis percobaan] */
    public static function parsePhone(string $input): array
    {
        if (self::enabled() && preg_match('/^(\+?\d+)\s*([rxd])$/i', trim($input), $m)) {
            return [$m[1], self::SUFFIXES[strtolower($m[2])]];
        }

        return [$input, 'genuine'];
    }

    public static function enabled(): bool
    {
        return (bool) config('voice.collect');
    }

    /**
     * Simpan rekaman login dan salinan rekaman pendaftaran akunnya.
     * Kegagalan menyimpan hanya dicatat ke log, supaya login tetap berjalan.
     *
     * @return array konteks tambahan untuk VoiceVerificationLogger
     */
    public function store(User $account, string $wavPath, string $type = 'genuine'): array
    {
        $context = [
            'attempt_type' => $type,
            'speaker_name' => $type === 'impostor' ? 'Penjaga booth' : $account->name,
            'speaker_phone' => $type === 'impostor' ? null : $account->phone,
        ];

        try {
            // WAV 16 kHz yang sama persis dengan yang dinilai AI server
            $context['audio_path'] = $this->put(sprintf('%s/login/%s_akun%d_%s.wav', self::FOLDER,
                now(VoiceVerificationLogger::TIMEZONE)->format('Ymd_His'), $account->id, uniqid()), $wavPath);

            // Disalin karena aslinya terhapus saat user ganti model
            $context['enroll_path'] = $this->put(sprintf('%s/enroll/akun%d_%s', self::FOLDER,
                $account->id, basename($account->voice_path)), Storage::disk('public')->path($account->voice_path));
        } catch (\Throwable $e) {
            Log::error('Data uji gagal disimpan: ' . $e->getMessage());
        }

        return $context;
    }

    protected function put(string $path, string $source): string
    {
        if (Storage::disk('local')->exists($path)) {
            return $path;
        }

        $audio = is_file($source) ? file_get_contents($source) : false;
        if (!$audio || !Storage::disk('local')->put($path, $audio)) {
            throw new \RuntimeException($path);
        }

        return $path;
    }
}
