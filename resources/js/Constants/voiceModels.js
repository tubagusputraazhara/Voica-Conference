// Pilihan model verifikasi suara (layer 2), dipakai di halaman pendaftaran dan pengaturan.
// Teksnya untuk pengguna umum dan mengikuti hasil uji internal pada threshold aplikasi:
// ECAPA-TDNN lebih jarang menerima suara orang lain, ResNet-34 lebih ringan dan cepat.
export const VOICE_MODELS = [
    {
        value: 'ecapa',
        label: 'ECAPA-TDNN',
        tag: 'Lebih ketat',
        desc: 'Lebih teliti menolak suara orang lain, sehingga akun lebih terjaga. Prosesnya sedikit lebih lama.',
    },
    {
        value: 'resnet34',
        label: 'ResNet-34',
        tag: 'Lebih cepat',
        desc: 'Lebih ringan dan cepat diproses. Namun, lebih longgar, sehingga suara orang lain lebih mungkin diterima.',
    },
];

export const VOICE_MODEL_INTRO =
    'Model adalah AI yang memeriksa apakah suara saat login benar suara Anda, bukan suara orang lain.';

export const VOICE_MODEL_HINT = 'Bingung memilih? Gunakan ECAPA-TDNN, pilihan bawaan VOICA.';
