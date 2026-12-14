<?php

namespace App\Console\Commands;

use App\Models\User;
use Illuminate\Console\Command;
use Illuminate\Support\Facades\DB;

class VoiceLabel extends Command
{
    protected $signature = 'voice:label
        {id? : Nomor data, boleh beberapa dipisah koma (25,28,31). Kosongkan untuk melihat 20 data terakhir}
        {type? : genuine (pemilik akun), impostor (orang lain), replay (putar rekaman), skip (jangan dihitung)}
        {--speaker= : Nomor telepon atau nama orang yang sebenarnya berbicara, wajib untuk impostor}';

    protected $description = 'Lihat data uji suara, atau betulkan siapa yang sebenarnya berbicara';

    public function handle(): int
    {
        $logs = fn () => DB::table('voice_verification_logs')->whereNotNull('attempt_type');

        if ($this->argument('id')) {
            $ids = array_unique(array_map('trim', explode(',', $this->argument('id'))));
            $rows = $logs()->whereIn('id', $ids)->get();
            $type = $this->argument('type');

            if ($rows->count() !== count($ids)) {
                $this->error('Ada nomor data yang tidak ditemukan. Tidak ada yang diubah.');
                return self::FAILURE;
            }
            if (!in_array($type, ['genuine', 'impostor', 'replay', 'skip'], true)) {
                $this->error('Jenis harus genuine, impostor, replay, atau skip.');
                return self::FAILURE;
            }

            $speaker = null;
            if ($type === 'impostor') {
                $input = trim((string) $this->option('speaker'));
                $user = $input === '' ? null : User::where('phone', $input)->orWhere('name', $input)->first();
                if ($input === '' || ($user && $rows->contains('user_id', $user->id)) || (!$user && is_numeric($input))) {
                    $this->error('Isi --speaker dengan nomor telepon terdaftar atau nama orang lain yang berbicara.');
                    return self::FAILURE;
                }
                $speaker = ['speaker_name' => $user->name ?? $input, 'speaker_phone' => $user?->phone];
            }

            foreach ($rows as $row) {
                $actual = $speaker ?? ['speaker_name' => $row->account_name, 'speaker_phone' => $row->account_phone];
                $logs()->where('id', $row->id)->update(['attempt_type' => $type] + $actual);
                $this->info("Data {$row->id} sekarang: {$type}, pembicara {$actual['speaker_name']}.");
            }
        }

        $this->table(
            ['No', 'Waktu', 'Akun', 'No. HP', 'Model', 'Skor %', 'Hasil', 'Jenis', 'Pembicara', 'Rekaman'],
            $logs()->orderByDesc('id')->limit(20)->get()->map(fn ($r) => [
                $r->id, $r->created_at, $r->account_name, $r->account_phone, $r->voice_model, $r->ecapa_similarity,
                !$r->success ? 'error' : ($r->is_match ? 'diterima' : 'ditolak'),
                $r->attempt_type, $r->speaker_name, $r->audio_path ? 'ada' : 'TIDAK ADA',
            ])->all()
        );

        return self::SUCCESS;
    }
}
