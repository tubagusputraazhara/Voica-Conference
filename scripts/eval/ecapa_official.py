#!/usr/bin/env python3
"""
ECAPA-TDNN resmi SpeechBrain (speechbrain/spkrec-ecapa-voxceleb) dengan
pipeline bawaannya -- KHUSUS untuk eksperimen paper, tidak dipakai aplikasi.

Beda dengan scripts/voice_processor_ecapa.py (versi aplikasi Voica, sengaja
tidak diubah):
- bobot: embedding_model.ckpt asli hasil latih VoxCeleb, bukan
  finetuned_ecapa.ckpt (fine-tune data Indonesia);
- fitur: Fbank SpeechBrain + normalisasi mean per kalimat (sesuai
  hyperparams.yaml), bukan log-mel torchaudio tanpa normalisasi.

Dengan begitu ketiga backbone di paper sama-sama dipakai dalam bentuk resmi
(pretrained VoxCeleb + preprocessing bawaan masing-masing): ECAPA-TDNN
(modul ini), ResNet-34 (voice_processor_resnet34.py), WavLM
(voice_processor_wavlm.py).

Antarmukanya sama dengan voice_processor_*.py (get_verifier,
extract_embedding, compute_similarity, embedding_model, MODEL_NAME, DEVICE)
supaya bisa dipakai extract_embeddings.py, duration_test.py, dan
benchmark_resource.py dengan nama backbone 'ecapa_official'.
"""

import os
import sys
import numpy as np
import torch
import torchaudio
import torchaudio.transforms as T

# Monkeypatch yang sama dengan voice_processor_ecapa.py: speechbrain 0.5.x
# memanggil fungsi backend torchaudio yang sudah dihapus di torchaudio >= 2.1.
if not hasattr(torchaudio, "list_audio_backends"):
    torchaudio.list_audio_backends = lambda: ["soundfile"]
if not hasattr(torchaudio, "set_audio_backend"):
    torchaudio.set_audio_backend = lambda backend: None

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(os.path.dirname(SCRIPT_DIR))
MODEL_DIR = os.path.join(PROJECT_DIR, "pretrained_models", "spkrec-ecapa-voxceleb")
MODEL_NAME = "ECAPA-TDNN"

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


class EcapaOfficialVerifier:
    """Speaker verifier memakai EncoderClassifier SpeechBrain apa adanya."""

    def __init__(self, device: str = "cpu"):
        from speechbrain.pretrained import EncoderClassifier

        self.device = device
        self.sample_rate = 16000
        self.resamplers = {}

        # savedir = folder model itu sendiri supaya SpeechBrain tidak membuat
        # symlink (butuh hak admin di Windows); pretrained_path diarahkan ke
        # folder lokal supaya tidak mengunduh ulang dari HuggingFace.
        self.classifier = EncoderClassifier.from_hparams(
            source=MODEL_DIR,
            savedir=MODEL_DIR,
            overrides={"pretrained_path": MODEL_DIR},
            run_opts={"device": device},
        )
        self.embedding_model = self.classifier.mods.embedding_model

    def extract_embedding(self, audio_path: str) -> np.ndarray:
        """Baca audio seperti voice_processor_ecapa.py, lalu encode_batch() SpeechBrain."""
        from pathlib import Path
        audio_path = str(Path(audio_path).resolve())
        try:
            import soundfile as sf
            data, fs = sf.read(audio_path)

            if data.dtype != 'float32':
                data = data.astype('float32')

            if len(data.shape) == 1:
                signal = torch.from_numpy(data).unsqueeze(0)
            else:
                signal = torch.from_numpy(data).transpose(0, 1)

        except Exception:
            import librosa
            data, fs = librosa.load(audio_path, sr=None)
            signal = torch.from_numpy(data).unsqueeze(0)

        if fs != self.sample_rate:
            if fs not in self.resamplers:
                self.resamplers[fs] = T.Resample(fs, self.sample_rate)
            signal = self.resamplers[fs](signal)

        if signal.shape[0] > 1:
            signal = torch.mean(signal, dim=0, keepdim=True)

        # [1, samples] -> Fbank -> mean norm -> ECAPA -> [1, 1, 192]
        with torch.no_grad():
            embedding = self.classifier.encode_batch(signal)

        return embedding.squeeze().cpu().numpy()

    def compute_similarity(self, emb1: np.ndarray, emb2: np.ndarray) -> float:
        """Cosine similarity (range: [-1, 1])"""
        emb1_norm = emb1 / (np.linalg.norm(emb1) + 1e-10)
        emb2_norm = emb2 / (np.linalg.norm(emb2) + 1e-10)
        return float(np.dot(emb1_norm, emb2_norm))


_verifier = None


def get_verifier():
    global _verifier
    if _verifier is None:
        print(f"Loading {MODEL_NAME} (SpeechBrain resmi, {MODEL_DIR})...", file=sys.stderr)
        _verifier = EcapaOfficialVerifier(DEVICE)
        print(f"Model loaded on {DEVICE}!", file=sys.stderr)
    return _verifier
