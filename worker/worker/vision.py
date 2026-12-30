"""Batched vision scoring with on-disk hash cache and mock heuristics."""

from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

import cv2
import httpx

from .config import Config


def _frame_jpeg_b64(path: str, t_s: float = 1.0) -> str:
    cap = cv2.VideoCapture(path)
    cap.set(cv2.CAP_PROP_POS_MSEC, t_s * 1000)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return ""
    ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
    if not ok:
        return ""
    return base64.b64encode(buf.tobytes()).decode("ascii")


def _mock_score(shot_meta: dict[str, Any]) -> dict[str, Any]:
    blur = shot_meta.get("blur_laplacian_mean", 0)
    dark = shot_meta.get("darkness_mean", 0.5)
    shake = shot_meta.get("shake_mean", 0.0)
    quality = min(1.0, blur / 200.0) * (1.0 - min(0.5, shake * 5)) * (1.0 - min(0.4, dark))
    label = "performance" if shot_meta.get("face_crop_x", 0.5) > 0.35 else "broll"
    if dark > 0.6:
        label = "night"
    if blur < 40:
        label = "soft"
    return {
        "label": label,
        "hook_score": round(0.3 + quality * 0.7, 3),
        "energy": round(quality, 3),
        "face_present": shot_meta.get("face_crop_x", 0.5) > 0.2,
        "provider": "mock",
    }


class VisionCache:
    def __init__(self, work_dir: Path):
        self.path = work_dir / "vision_cache.json"
        self._data: dict[str, Any] = {}
        if self.path.exists():
            try:
                self._data = json.loads(self.path.read_text())
            except json.JSONDecodeError:
                self._data = {}

    def get(self, key: str) -> dict[str, Any] | None:
        return self._data.get(key)

    def set(self, key: str, value: dict[str, Any]) -> None:
        self._data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self._data, indent=1))


def _cache_key(clip_id: str, frame_b64: str) -> str:
    h = hashlib.sha256(frame_b64.encode("ascii")).hexdigest()[:16]
    return f"{clip_id}:{h}"


def _gemini_score(cfg: Config, prompt: str, image_b64: str) -> dict[str, Any]:
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "gemini-2.0-flash:generateContent"
    )
    body = {
        "contents": [
            {
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": image_b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.2, "maxOutputTokens": 256},
    }
    with httpx.Client(timeout=60.0) as client:
        r = client.post(url, params={"key": cfg.gemini_api_key}, json=body)
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    try:
        return json.loads(text.strip().strip("`").replace("json\n", ""))
    except json.JSONDecodeError:
        return {"label": "unknown", "hook_score": 0.5, "energy": 0.5, "raw": text[:200]}


def _openai_score(cfg: Config, prompt: str, image_b64: str) -> dict[str, Any]:
    url = "https://api.openai.com/v1/chat/completions"
    body = {
        "model": "gpt-4o-mini",
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:image/jpeg;base64,{image_b64}"},
                    },
                ],
            }
        ],
        "max_tokens": 256,
    }
    headers = {"Authorization": f"Bearer {cfg.openai_api_key}"}
    with httpx.Client(timeout=60.0) as client:
        r = client.post(url, headers=headers, json=body)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    try:
        return json.loads(text.strip().strip("`").replace("json\n", ""))
    except json.JSONDecodeError:
        return {"label": "unknown", "hook_score": 0.5, "energy": 0.5, "raw": text[:200]}


PROMPT = (
    "Analyze this music-video frame. Reply JSON only with keys: "
    'label (performance|broll|night|soft), hook_score (0-1), energy (0-1), face_present (bool).'
)


def score_clip(
    cfg: Config,
    cache: VisionCache,
    clip_id: str,
    clip_path: str,
    shot_meta: dict[str, Any],
) -> dict[str, Any]:
    frame_b64 = _frame_jpeg_b64(clip_path, t_s=min(2.0, shot_meta.get("duration_s", 2.0) * 0.25))
    if not frame_b64:
        return _mock_score(shot_meta)
    key = _cache_key(clip_id, frame_b64)
    cached = cache.get(key)
    if cached:
        return cached

    if not cfg.vision_api_available():
        result = _mock_score(shot_meta)
        cache.set(key, result)
        return result

    try:
        if cfg.vision_provider == "openai":
            result = _openai_score(cfg, PROMPT, frame_b64)
            result["provider"] = "openai"
        else:
            result = _gemini_score(cfg, PROMPT, frame_b64)
            result["provider"] = "gemini"
    except Exception:
        result = _mock_score(shot_meta)
    cache.set(key, result)
    return result


def score_all(
    cfg: Config,
    work_dir: Path,
    clips: dict[str, str],
    shot_meta: dict[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    cache = VisionCache(work_dir)
    out: dict[str, dict[str, Any]] = {}
    for clip_id, path in clips.items():
        meta = shot_meta.get(clip_id, {})
        out[clip_id] = score_clip(cfg, cache, clip_id, path, meta)
    out_path = work_dir / "vision.json"
    out_path.write_text(json.dumps(out, indent=1))
    return out