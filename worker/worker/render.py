"""Render EDL to 16:9 main or 9:16 vertical with grading and concat."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

from .constants import (
    AAC_BITRATE,
    AAC_SAMPLE_RATE,
    CRF,
    FPS,
    FPS_N,
    FPS_D,
    HEIGHT,
    VERT_CROP_W,
    WIDTH,
)
from .edl import Shot, expand_edl, load_edl, EDLRow


def default_grade(clip: str) -> str:
    return (
        "scale=in_range=full:out_range=tv,format=yuv420p,"
        "eq=gamma=1.05:contrast=1.06:saturation=1.07,"
        "curves=all='0/0 0.06/0.045 0.5/0.5 0.92/0.94 1/1',"
        "unsharp=5:5:0.3:5:5:0.0"
    )


def grade_from_stats(clip: str, stats: dict[str, tuple[float, float, float]] | None = None) -> str:
    stats = stats or {}
    if clip not in stats:
        return default_grade(clip)
    _, u, v = stats[clip]
    wb = 0.35
    du = -(u - 128) * wb
    dv = -(v - 128) * wb
    return (
        f"lutyuv=u='clip(val+({du:.1f}),0,255)':v='clip(val+({dv:.1f}),0,255)',"
        f"scale=in_range=full:out_range=tv,format=yuv420p,"
        "eq=gamma=1.06:contrast=1.06:saturation=1.07,"
        "curves=all='0/0 0.06/0.045 0.5/0.5 0.92/0.94 1/1',"
        "unsharp=5:5:0.3:5:5:0.0"
    )


def vertical_vf(crop_x: float) -> str:
    x = int(min(max(crop_x * WIDTH - VERT_CROP_W / 2, 0), WIDTH - VERT_CROP_W))
    return (
        f",crop={VERT_CROP_W}:{HEIGHT}:{x}:0,"
        "scale=1080:1920:flags=lanczos,setsar=1"
    )


def render_segments(
    shots: list[Shot],
    clips_dir: Path,
    work_dir: Path,
    mode: str,
    color_stats: dict[str, tuple[float, float, float]] | None = None,
    preview: bool = False,
) -> tuple[list[str], list[Shot]]:
    seg_dir = work_dir / f"seg_{mode}"
    seg_dir.mkdir(parents=True, exist_ok=True)
    lst: list[str] = []
    for k, s in enumerate(shots):
        vf = grade_from_stats(s.clip, color_stats)
        if mode.startswith("vertical"):
            vf += vertical_vf(s.crop_x)
        key = hashlib.md5(repr((s.clip, s.src, s.n, vf)).encode()).hexdigest()[:12]
        out = seg_dir / f"{key}.mkv"
        lst.append(str(out))
        if out.exists():
            continue
        src_clip = clips_dir / f"{s.clip}.mp4"
        if not src_clip.exists():
            src_clip = clips_dir / s.clip
        preset = "ultrafast"
        qp = "0" if preview else None
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-ss",
            f"{s.src:.4f}",
            "-i",
            str(src_clip),
            "-an",
            "-vf",
            vf,
            "-frames:v",
            str(s.n),
            "-r",
            f"{FPS_N}/{FPS_D}",
            "-c:v",
            "libx264",
            "-preset",
            preset,
        ]
        if qp:
            cmd += ["-qp", qp]
        else:
            cmd += ["-crf", "18"]
        cmd.append(str(out))
        subprocess.run(cmd, check=True)
    list_path = seg_dir / "list.txt"
    list_path.write_text("".join(f"file '{Path(p).name}'\n" for p in lst))
    (seg_dir / "shots.json").write_text(json.dumps([s.__dict__ for s in shots], indent=0))
    return lst, shots


def mux_final(
    seg_list_file: Path,
    audio_path: str,
    output_path: Path,
    mode: str,
    audio_ss: float = 0.0,
    fade_in: float = 1.2,
    fade_out_start: float | None = None,
) -> str:
    shots = json.loads((seg_list_file.parent / "shots.json").read_text())
    total_frames = sum(s["n"] for s in shots)
    dur = total_frames / FPS
    fo = fade_out_start if fade_out_start is not None else max(0, dur - 6.0)
    vf = f"fade=t=in:st=0:d={fade_in},fade=t=out:st={fo}:d={dur - fo:.3f},format=yuv420p"
    aud_cmd = ["-ss", f"{audio_ss:.4f}", "-i", audio_path] if audio_ss else ["-i", audio_path]
    af = []
    if mode.startswith("vertical"):
        af = ["-af", f"afade=t=in:d=0.3,afade=t=out:st={dur - 0.8:.3f}:d=0.8"]
    cmd = (
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(seg_list_file),
        ]
        + aud_cmd
        + [
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-vf",
            vf,
        ]
        + af
        + [
            "-c:v",
            "libx264",
            "-profile:v",
            "high",
            "-preset",
            "slow",
            "-crf",
            str(CRF),
            "-pix_fmt",
            "yuv420p",
            "-color_range",
            "tv",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-r",
            f"{FPS_N}/{FPS_D}",
            "-c:a",
            "aac",
            "-b:a",
            AAC_BITRATE,
            "-ar",
            str(AAC_SAMPLE_RATE),
            "-t",
            f"{dur:.4f}",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
    )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(cmd, check=True)
    return str(output_path)


def render_project(
    work_dir: Path,
    clips_dir: Path,
    audio_path: str,
    edl_path: Path,
    sync_map: dict[str, float],
    song_dur: float,
    beats: list[float],
    out_main: Path,
    mode: str = "main",
    hook_t0: float | None = None,
    color_stats: dict[str, tuple[float, float, float]] | None = None,
    preview: bool = False,
) -> dict[str, Any]:
    rows = load_edl(edl_path)
    t0, t1 = 0.0, song_dur
    if mode.startswith("vertical"):
        t0 = hook_t0 or 0.0
        t1 = t0 + 30.0
    shots = expand_edl(rows, sync_map, song_dur, t0=t0, t1=t1, beats=beats)
    _, _ = render_segments(shots, clips_dir, work_dir, mode, color_stats, preview=preview)
    seg_dir = work_dir / f"seg_{mode}"
    audio_ss = t0 if mode.startswith("vertical") else 0.0
    mux_final(
        seg_dir / "list.txt",
        audio_path,
        out_main if mode == "main" else work_dir / f"hook_{mode}.mp4",
        mode,
        audio_ss=audio_ss,
        fade_in=0.4 if mode.startswith("vertical") else 1.2,
    )
    return {
        "mode": mode,
        "shots": len(shots),
        "output": str(out_main if mode == "main" else work_dir / f"hook_{mode}.mp4"),
        "hook_t0": t0,
    }