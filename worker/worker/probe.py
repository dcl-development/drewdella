"""FFprobe metadata and clip normalization to 1920x1080 @ 30000/1001."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from .constants import FPS_N, FPS_D, HEIGHT, WIDTH


def ffprobe(path: str) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        path,
    ]
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def video_stream(probe: dict[str, Any]) -> dict[str, Any] | None:
    for s in probe.get("streams", []):
        if s.get("codec_type") == "video":
            return s
    return None


def duration_s(probe: dict[str, Any]) -> float:
    fmt = probe.get("format", {})
    if "duration" in fmt:
        return float(fmt["duration"])
    vs = video_stream(probe)
    if vs and "duration" in vs:
        return float(vs["duration"])
    return 0.0


def normalize_clip(src: str, dst: str, force: bool = False) -> str:
    """Scale/pad to 1920x1080, CFR 30000/1001, keep audio."""
    dst_path = Path(dst)
    if dst_path.exists() and not force:
        return str(dst_path)
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    vf = (
        f"scale={WIDTH}:{HEIGHT}:force_original_aspect_ratio=decrease,"
        f"pad={WIDTH}:{HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-i",
        src,
        "-vf",
        vf,
        "-r",
        f"{FPS_N}/{FPS_D}",
        "-c:v",
        "libx264",
        "-preset",
        "fast",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(dst_path),
    ]
    subprocess.run(cmd, check=True)
    return str(dst_path)


def probe_summary(path: str) -> dict[str, Any]:
    p = ffprobe(path)
    vs = video_stream(p) or {}
    return {
        "path": path,
        "duration_s": round(duration_s(p), 3),
        "width": vs.get("width"),
        "height": vs.get("height"),
        "fps": vs.get("avg_frame_rate"),
        "codec": vs.get("codec_name"),
    }