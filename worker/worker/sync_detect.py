"""Per-clip audio sync detection (port of sync.py) with drift verification."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from .audio import (
    envelope_sync,
    load_audio,
    multi_point_drift,
    onset_envelope,
    refine_waveform_offset,
)
from .constants import HOP_SYNC, SR_SYNC


def sync_one_clip(song: np.ndarray, song_env: np.ndarray, clip_path: str) -> dict[str, Any]:
    clip = load_audio(clip_path, sr=SR_SYNC)
    ce = onset_envelope(clip, sr=SR_SYNC, hop=HOP_SYNC)
    off, norm, ratio = envelope_sync(song_env, ce, hop=HOP_SYNC, sr=SR_SYNC)
    refined = refine_waveform_offset(song, clip, off, sr=SR_SYNC)
    rms = float(np.sqrt((clip**2).mean())) if clip.size else 0.0
    drift = multi_point_drift(song, clip, refined, sr=SR_SYNC)
    max_drift = max((abs(d["local_drift_s"]) for d in drift), default=0.0)
    return {
        "song_offset": round(float(off), 3),
        "refined": round(float(refined), 3),
        "score": round(float(norm), 3),
        "peak_ratio": round(float(ratio), 2),
        "dur": round(len(clip) / SR_SYNC, 2),
        "rms": round(rms, 4),
        "syncable": bool(rms > 0.005 and ratio > 1.2 and norm > 0.01),
        "drift_points": drift,
        "max_drift_s": round(max_drift, 4),
    }


def sync_all_clips(song_path: str, clip_paths: dict[str, str], out_path: str | Path) -> dict[str, Any]:
    song = load_audio(song_path, sr=SR_SYNC)
    song_env = onset_envelope(song, sr=SR_SYNC, hop=HOP_SYNC)
    out: dict[str, Any] = {}
    for clip_id, path in sorted(clip_paths.items()):
        out[clip_id] = sync_one_clip(song, song_env, path)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=1))
    return out