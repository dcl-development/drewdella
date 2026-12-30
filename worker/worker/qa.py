"""QA: duration, AV sync xcorr, blackdetect, AI review stub."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import fftconvolve

from .audio import load_audio
from .constants import FPS, SR_SYNC


def probe_duration(path: str) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    return float(out) if out else 0.0


def av_offset_at(render_path: str, song_path: str, song_t: float, window_s: float = 5.0) -> float:
    a = load_audio(render_path, ss=0, duration=window_s)
    b = load_audio(song_path, ss=max(0, song_t - 0.5), duration=window_s + 1.0)
    if a.size == 0 or b.size == 0:
        return 999.0
    x = fftconvolve(b, a[::-1], mode="valid")
    return float(np.argmax(x) / SR_SYNC - 0.5)


def blackdetect(path: str, min_duration: float = 0.35) -> list[dict[str, float]]:
    proc = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            path,
            "-vf",
            f"blackdetect=d={min_duration}:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    events: list[dict[str, float]] = []
    for line in proc.stderr.splitlines():
        if "black_start:" in line:
            m = re.search(r"black_start:([\d.]+).*black_end:([\d.]+)", line)
            if m:
                events.append({"start": float(m.group(1)), "end": float(m.group(2))})
    return events


def ai_review_stub(render_path: str, edl_path: Path | None = None) -> dict[str, Any]:
    return {
        "status": "stub",
        "summary": "Automated narrative review not configured; manual review recommended.",
        "render": render_path,
        "edl": str(edl_path) if edl_path else None,
    }


def run_qa(
    render_path: str,
    song_path: str,
    expected_dur: float | None = None,
    song_offset_t: float = 0.0,
    edl_path: Path | None = None,
) -> dict[str, Any]:
    dur = probe_duration(render_path)
    av_checks = []
    for t in [3.0, 15.0, min(dur * 0.5, 60.0)]:
        if t < dur - 2:
            off = av_offset_at(render_path, song_path, song_offset_t + t)
            av_checks.append({"render_t": t, "av_offset_s": round(off, 4)})
    blacks = blackdetect(render_path)
    issues: list[str] = []
    if expected_dur and abs(dur - expected_dur) > 0.5:
        issues.append(f"duration_mismatch:{dur:.2f}vs{expected_dur:.2f}")
    for c in av_checks:
        if abs(c["av_offset_s"]) > 0.08:
            issues.append(f"av_drift@{c['render_t']}:{c['av_offset_s']}")
    if blacks:
        issues.append(f"black_segments:{len(blacks)}")
    return {
        "duration_s": round(dur, 3),
        "frames_expected": int(round(dur * FPS)),
        "av_checks": av_checks,
        "black_segments": blacks,
        "issues": issues,
        "ai_review": ai_review_stub(render_path, edl_path),
        "pass": len(issues) == 0,
    }


def write_qa_report(data: dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))