<?php

use Illuminate\Database\Migrations\Migration;
use Illuminate\Database\Schema\Blueprint;
use Illuminate\Support\Facades\Schema;

return new class extends Migration
{
    public function up(): void
    {
        Schema::table('voice_verification_logs', function (Blueprint $table) {
            // Account being accessed + the model it is verified with
            $table->string('voice_model', 20)->nullable()->after('action');
            $table->string('account_name')->nullable()->after('voice_model');
            $table->string('account_phone', 30)->nullable()->after('account_name');

            // Only filled in data collection mode (VOICE_COLLECT=true)
            $table->string('attempt_type', 20)->nullable()->after('account_phone'); // genuine, impostor, replay
            $table->string('speaker_name')->nullable()->after('attempt_type');
            $table->string('speaker_phone', 30)->nullable()->after('speaker_name');
            $table->string('audio_path')->nullable()->after('speaker_phone');
            $table->string('enroll_path')->nullable()->after('audio_path');
            $table->index('attempt_type');
        });
    }

    public function down(): void
    {
        Schema::table('voice_verification_logs', function (Blueprint $table) {
            $table->dropIndex(['attempt_type']);
            $table->dropColumn([
                'voice_model', 'account_name', 'account_phone', 'attempt_type',
                'speaker_name', 'speaker_phone', 'audio_path', 'enroll_path',
            ]);
        });
    }
};
