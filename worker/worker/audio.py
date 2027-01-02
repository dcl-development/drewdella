"""FFmpeg audio load, onset envelope, and cross-correlation helpers."""

from __future__ import annotations

import subprocess
from typing import Sequence

import librosa
import numpy as np
from scipy.signal import fftconvolve

from .constants import HOP_SYNC, SR_SYNC


def load_audio(path: str, sr: int = SR_SYNC, ss: float | None = None, duration: float | None = None) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error"]
    if ss is not None:
        cmd += ["-ss", f"{ss:.6f}"]
    cmd += ["-i", path]
    if duration is not None:
        cmd += ["-t", f"{duration:.6f}"]
    cmd += ["-ac", "1", "-ar", str(sr), "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=False).stdout
    if not raw:
        return np.zeros(0, dtype=np.float32)
    return np.frombuffer(raw, dtype=np.float32).copy()


def onset_envelope(x: np.ndarray, sr: int = SR_SYNC, hop: int = HOP_SYNC) -> np.ndarray:
    if x.size == 0:
        return np.zeros(1, dtype=np.float32)
    o = librosa.onset.onset_strength(y=x, sr=sr, hop_length=hop)
    o = (o - o.mean()) / (o.std() + 1e-9)
    return o.astype(np.float32)


def xcorr_lag(ref: np.ndarray, query: np.ndarray) -> tuple[int, float]:
    """Return lag index and peak strength (ref frame where query best aligns)."""
    if ref.size == 0 or query.size == 0:
        return 0, 0.0
    xc = fftconvolve(ref, query[::-1], mode="full")
    lag = int(np.argmax(xc)) - (len(query) - 1)
    norm = float(xc.max()) / max(len(query), 1)
    return lag, norm


def peak_ratio(xc: np.ndarray) -> float:
    if xc.size == 0:
        return 0.0
    xs = xc.copy()
    k = int(np.argmax(xs))
    lo, hi = max(0, k - 50), min(len(xs), k + 50)
    xs[lo:hi] = -1e9
    return float(xc.max()) / max(float(xs.max()), 1e-9)


def refine_waveform_offset(
    song: np.ndarray,
    clip: np.ndarray,
    coarse_off_s: float,
    sr: int = SR_SYNC,
    window_s: float = 8.0,
    pad_s: float = 1.0,
) -> float:
    seg = clip[: min(len(clip), int(window_s * sr))]
    s0 = int(coarse_off_s * sr)
    a = max(0, s0 - int(pad_s * sr))
    b = min(len(song), s0 + len(seg) + int(pad_s * sr))
    ref = song[a:b]
    if len(ref) <= len(seg) or seg.size == 0:
        return coarse_off_s
    xr = fftconvolve(ref, seg[::-1], mode="valid")
    if xr.size <= 1:
        return coarse_off_s
    return (a + int(np.argmax(np.abs(xr)))) / sr


def envelope_sync(
    song_env: np.ndarray,
    clip_env: np.ndarray,
    hop: int = HOP_SYNC,
    sr: int = SR_SYNC,
) -> tuple[float, float, float]:
    xc = fftconvolve(song_env, clip_env[::-1], mode="full")
    lag, norm = xcorr_lag(song_env, clip_env)
    ratio = peak_ratio(xc)
    off_s = lag * hop / sr
    return off_s, norm, ratio


def multi_point_drift(
    song: np.ndarray,
    clip: np.ndarray,
    base_offset_s: float,
    sr: int = SR_SYNC,
    song_times_s: Sequence[float] | None = None,
) -> list[dict]:
    """Verify sync offset at multiple song timestamps; report local drift."""
    if song_times_s is None:
        song_times_s = [10, 60, 120, 180, 230]
    rows = []
    for t in song_times_s:
        clip_start = t + base_offset_s
        c0 = int(clip_start * sr)
        seg = clip[c0 : c0 + sr * 6] if c0 >= 0 else clip[: sr * 6]
        if seg.size < sr:
            continue
        a = int(max(0, (t - 1.0) * sr))
        ref = song[a : a + len(seg) + sr * 2]
        if len(ref) <= len(seg):
            continue
        xr = fftconvolve(ref, seg[::-1], mode="valid")
        k = int(np.argmax(np.abs(xr)))
        local = (a + k) / sr - clip_start
        rows.append({"song_t": float(t), "local_drift_s": round(float(local), 4)})
    return rows