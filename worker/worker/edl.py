"""Auto EDL generation from song structure, sync, vision, and editorial rules."""

from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Literal

from .constants import FPS


InPoint = float | Literal["sync"]


@dataclass
class EDLRow:
    song_t: float
    clip: str
    in_point: InPoint
    crop_x: float


@dataclass
class Shot:
    clip: str
    src: float
    f0: int
    n: int
    song_t: float
    crop_x: float


def snap_beat(t: float, beats: list[float], exempt: set[float] | None = None) -> float:
    if exempt and t in exempt:
        return t
    if not beats:
        return t
    return min(beats, key=lambda b: abs(b - t))


def _fr(t: float) -> int:
    return int(round(t * FPS))


def expand_edl(
    rows: list[EDLRow],
    sync_map: dict[str, float],
    song_dur: float,
    t0: float = 0.0,
    t1: float | None = None,
    snap_exempt: set[float] | None = None,
    beats: list[float] | None = None,
) -> list[Shot]:
    if t1 is None:
        t1 = song_dur
    beats = beats or []
    snapped = [(snap_beat(r.song_t, beats, snap_exempt), r) for r in rows]
    snapped.sort(key=lambda x: x[0])
    out: list[Shot] = []
    for k, (t, row) in enumerate(snapped):
        e = snapped[k + 1][0] if k + 1 < len(snapped) else song_dur
        s, e2 = max(t, t0), min(e, t1)
        if e2 <= s:
            continue
        f0, f1 = _fr(s - t0), _fr(e2 - t0)
        if f1 <= f0:
            continue
        song_t = t0 + f0 / FPS
        if row.in_point == "sync":
            src = song_t + sync_map.get(row.clip, 0.0)
        else:
            src = float(row.in_point) + (s - t)
        out.append(
            Shot(
                clip=row.clip,
                src=round(src, 4),
                f0=f0,
                n=f1 - f0,
                song_t=round(song_t, 3),
                crop_x=row.crop_x,
            )
        )
    return out


def _pick_clip(
    pool: list[str],
    vision: dict[str, dict[str, Any]],
    shots: dict[str, dict[str, Any]],
    last_labels: list[str],
    prefer_sync: bool,
    sync_data: dict[str, dict[str, Any]],
) -> str | None:
    scored: list[tuple[float, str]] = []
    for cid in pool:
        v = vision.get(cid, {})
        s = shots.get(cid, {})
        if not s.get("usable", True):
            continue
        label = v.get("label", "broll")
        if len(last_labels) >= 2 and all(l == label for l in last_labels[-2:]):
            continue
        if prefer_sync and not sync_data.get(cid, {}).get("syncable"):
            continue
        score = float(v.get("hook_score", 0.5)) * float(v.get("energy", 0.5))
        score *= 1.2 if s.get("blur_laplacian_mean", 0) > 80 else 1.0
        scored.append((score, cid))
    if not scored:
        return pool[0] if pool else None
    scored.sort(reverse=True)
    return scored[0][1]


def auto_edl(
    song: dict[str, Any],
    sync_data: dict[str, dict[str, Any]],
    shots: dict[str, dict[str, Any]],
    vision: dict[str, dict[str, Any]],
    clip_ids: list[str],
) -> list[EDLRow]:
    beats = song.get("beats") or []
    downbeats = song.get("downbeats") or beats[::4]
    segments = song.get("segments") or []
    if len(segments) < 2:
        segments = [0.0, song.get("duration_s", 180) * 0.5, song.get("duration_s", 180)]

    sync_map = {k: v.get("refined", v.get("song_offset", 0.0)) for k, v in sync_data.items()}
    face_x = {k: shots.get(k, {}).get("face_crop_x", 0.5) for k in clip_ids}
    perf = [c for c in clip_ids if vision.get(c, {}).get("label") == "performance"]
    broll = [c for c in clip_ids if c not in perf] or clip_ids[:]

    rows: list[EDLRow] = []
    last_labels: list[str] = []
    t = 0.0
    seg_i = 0
    while t < song.get("duration_s", 180) - 4 and seg_i < len(segments) - 1:
        seg_end = segments[min(seg_i + 1, len(segments) - 1)]
        hold = 2.5 if seg_i % 2 else 4.0
        prefer_sync = seg_i % 3 == 1
        pool = perf if prefer_sync and perf else broll
        cid = _pick_clip(pool, vision, shots, last_labels, prefer_sync, sync_data)
        if not cid:
            break
        label = vision.get(cid, {}).get("label", "broll")
        last_labels.append(label)
        in_pt: InPoint = "sync" if sync_data.get(cid, {}).get("syncable") and prefer_sync else 2.0
        cx = face_x.get(cid, 0.5)
        if label == "performance":
            cx = max(cx, 0.42)
        rows.append(EDLRow(song_t=t, clip=cid, in_point=in_pt, crop_x=round(cx, 3)))
        t += hold
        if t >= seg_end:
            seg_i += 1
        if len(rows) > 80:
            break

    if downbeats:
        for i, row in enumerate(rows):
            if i % 3 == 0:
                rows[i] = EDLRow(
                    song_t=snap_beat(row.song_t, beats),
                    clip=row.clip,
                    in_point=row.in_point,
                    crop_x=row.crop_x,
                )
    return rows


def pick_hook_window(
    song: dict[str, Any],
    vision: dict[str, dict[str, Any]],
    window_s: float = 30.0,
) -> float:
    """Pick a 30s hook window maximizing vision hook scores near downbeats."""
    downbeats = song.get("downbeats") or song.get("beats") or [0.0]
    dur = float(song.get("duration_s", 180))
    best_t, best_score = downbeats[0] if downbeats else 0.0, -1.0
    for db in downbeats:
        if db + window_s > dur:
            continue
        score = db / dur
        score += 0.1 * len([1 for v in vision.values() if v.get("hook_score", 0) > 0.7])
        if score > best_score:
            best_score, best_t = score, db
    return float(best_t)


def validate_edl_rules(rows: list[EDLRow], vision: dict[str, dict[str, Any]]) -> list[str]:
    issues: list[str] = []
    labels = [vision.get(r.clip, {}).get("label", "?") for r in rows]
    for i in range(len(labels) - 2):
        if labels[i] == labels[i + 1] == labels[i + 2]:
            issues.append(f"three_same_label:{labels[i]}@{i}")
    for i in range(len(rows) - 1):
        gap = rows[i + 1].song_t - rows[i].song_t
        if gap < 0.8:
            issues.append(f"cut_too_fast@{i}:{gap:.2f}s")
    return issues


def write_edl(rows: list[EDLRow], path: str | Path) -> None:
    data = [asdict(r) for r in rows]
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1))


def load_edl(path: str | Path) -> list[EDLRow]:
    raw = json.loads(Path(path).read_text())
    rows: list[EDLRow] = []
    for row in raw:
        ip = row["in_point"]
        if ip != "sync":
            ip = float(ip)
        rows.append(
            EDLRow(
                song_t=float(row["song_t"]),
                clip=row["clip"],
                in_point=ip,
                crop_x=float(row["crop_x"]),
            )
        )
    return rows