"""Per-clip shot analysis: scenes, quality heuristics, face crop hint."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .constants import FPS, HEIGHT, WIDTH


def scene_cuts_ffmpeg(path: str, threshold: float = 0.35) -> list[float]:
    cmd = [
        "ffmpeg",
        "-v",
        "error",
        "-i",
        path,
        "-filter:v",
        f"select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    times: list[float] = [0.0]
    for line in proc.stderr.splitlines():
        if "pts_time:" in line:
            try:
                t = float(line.split("pts_time:")[1].split()[0])
                times.append(t)
            except (IndexError, ValueError):
                continue
    return sorted(set(times))


def _laplacian_blur(gray: np.ndarray) -> float:
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _darkness(gray: np.ndarray) -> float:
    return float(1.0 - gray.mean() / 255.0)


def _shake_score(prev: np.ndarray | None, gray: np.ndarray) -> float:
    if prev is None:
        return 0.0
    diff = cv2.absdiff(prev, gray)
    return float(diff.mean() / 255.0)


def _face_crop_x(frame_bgr: np.ndarray, cascade: cv2.CascadeClassifier) -> float | None:
    gray = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=4, minSize=(60, 60))
    if len(faces) == 0:
        return None
    x, _, w, _ = max(faces, key=lambda r: r[2] * r[3])
    return float((x + w / 2) / frame_bgr.shape[1])


def analyze_clip(path: str, sample_every_s: float = 2.0, max_samples: int = 60) -> dict[str, Any]:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        return {"error": "cannot_open", "path": path}

    cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(cascade_path)

    fps = cap.get(cv2.CAP_PROP_FPS) or FPS
    frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    dur = frame_count / fps if fps > 0 else 0.0

    step = max(1, int(fps * sample_every_s))
    blurs: list[float] = []
    darks: list[float] = []
    shakes: list[float] = []
    face_xs: list[float] = []
    prev_gray = None
    idx = 0
    sampled = 0

    while sampled < max_samples:
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        blurs.append(_laplacian_blur(gray))
        darks.append(_darkness(gray))
        shakes.append(_shake_score(prev_gray, gray))
        prev_gray = gray
        fx = _face_crop_x(frame, cascade)
        if fx is not None:
            face_xs.append(fx)
        idx += step
        sampled += 1

    cap.release()
    cuts = scene_cuts_ffmpeg(path)

    crop_x = float(np.median(face_xs)) if face_xs else 0.5
    return {
        "path": path,
        "duration_s": round(dur, 3),
        "scene_cuts_s": [round(t, 3) for t in cuts],
        "blur_laplacian_mean": round(float(np.mean(blurs)) if blurs else 0.0, 2),
        "darkness_mean": round(float(np.mean(darks)) if darks else 0.0, 3),
        "shake_mean": round(float(np.mean(shakes)) if shakes else 0.0, 4),
        "face_crop_x": round(crop_x, 3),
        "usable": bool(blurs and np.mean(blurs) > 30 and np.mean(darks) < 0.85),
    }


def analyze_all_clips(clips_dir: str | Path, out_path: str | Path) -> dict[str, Any]:
    clips_dir = Path(clips_dir)
    results: dict[str, Any] = {}
    for p in sorted(clips_dir.glob("*.mp4")):
        results[p.stem] = analyze_clip(str(p))
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=1))
    return results