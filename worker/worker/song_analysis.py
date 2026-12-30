"""Song tempo, beats, downbeats, and section boundaries."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import librosa
import numpy as np

from .audio import load_audio
from .constants import HOP_SONG, SR_SONG


def analyze_song(audio_path: str) -> dict[str, Any]:
    y = load_audio(audio_path, sr=SR_SONG)
    hop = HOP_SONG
    oenv = librosa.onset.onset_strength(y=y, sr=SR_SONG, hop_length=hop)
    tempo, beats = librosa.beat.beat_track(onset_envelope=oenv, sr=SR_SONG, hop_length=hop, start_bpm=92)
    bt = librosa.frames_to_time(beats, sr=SR_SONG, hop_length=hop)

    s = np.abs(librosa.stft(y, hop_length=hop))
    fr = librosa.fft_frequencies(sr=SR_SONG)
    low = librosa.onset.onset_strength(
        S=librosa.amplitude_to_db(s[fr < 150]),
        sr=SR_SONG,
        hop_length=hop,
    )
    sc = [low[beats[p :: 4]].mean() if len(beats[p::4]) else 0.0 for p in range(4)]
    ph = int(np.argmax(sc))
    db = bt[ph::4]

    chroma = librosa.feature.chroma_cqt(y=y, sr=SR_SONG, hop_length=hop)
    mf = librosa.feature.mfcc(y=y, sr=SR_SONG, hop_length=hop, n_mfcc=13)
    feat = np.vstack([librosa.util.sync(chroma, beats), librosa.util.sync(mf, beats)])
    bd = librosa.segment.agglomerative(feat, 12)
    bdt = bt[np.clip(bd, 0, len(bt) - 1)]

    dur_s = float(len(y) / SR_SONG)
    return {
        "duration_s": round(dur_s, 4),
        "tempo": float(np.atleast_1d(tempo)[0]),
        "beats": [round(float(b), 4) for b in bt],
        "downbeats": [round(float(b), 4) for b in db],
        "segments": [round(float(s), 3) for s in bdt],
        "downbeat_phase": ph,
    }


def write_song_json(audio_path: str, out_path: str | Path) -> dict[str, Any]:
    data = analyze_song(audio_path)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))
    return data