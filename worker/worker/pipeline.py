"""Orchestrate analysis → sync → EDL → render → QA for one job."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from .config import Config
from .db import update_progress
from .edl import auto_edl, pick_hook_window, validate_edl_rules, write_edl
from .probe import normalize_clip, probe_summary
from .qa import run_qa, write_qa_report
from .render import render_project
from .shots import analyze_all_clips
from .song_analysis import write_song_json
from .storage import download_prefix, upload_file
from .sync_detect import sync_all_clips
from .vision import score_all

log = logging.getLogger(__name__)


def _job_dirs(cfg: Config, job_id: str) -> Path:
    d = Path(cfg.work_root) / job_id
    for name in ("src", "clips", "work", "renders"):
        (d / name).mkdir(parents=True, exist_ok=True)
    return d


def _revision_rerender(
    cfg: Config,
    job_id: str,
    payload: dict[str, Any],
    root: Path,
) -> dict[str, Any]:
    from .revise import apply_patch_to_file

    work = root / "work"
    src = root / "src"
    clips = root / "clips"
    renders = root / "renders"
    r2_in = payload.get("r2_prefix_in", "")
    r2_out = payload.get("r2_prefix_out", f"editor/{job_id}/out")
    notes = payload.get("revision_notes") or ""

    if cfg.has_r2() and r2_in:
        download_prefix(cfg, r2_in, src)
        download_prefix(cfg, r2_out, work)

    audio_name = payload.get("audio", "audio.mp3")
    audio_path = src / audio_name
    if not audio_path.exists():
        raise FileNotFoundError(f"Missing song audio: {audio_path}")

    song_path = work / "song.json"
    if not song_path.exists():
        write_song_json(str(audio_path), song_path)
    song = json.loads(song_path.read_text())

    clip_paths: dict[str, str] = {}
    for mp4 in sorted(clips.glob("*.mp4")):
        clip_paths[mp4.stem] = str(mp4)
    if not clip_paths:
        for mp4 in sorted(src.glob("*.mp4")):
            cid = mp4.stem
            norm = clips / f"{cid}.mp4"
            if not norm.exists():
                normalize_clip(str(mp4), str(norm))
            clip_paths[cid] = str(norm)

    sync_path = work / "sync.json"
    sync_data = (
        json.loads(sync_path.read_text())
        if sync_path.exists()
        else sync_all_clips(str(audio_path), clip_paths, sync_path)
    )
    sync_map = {k: v.get("refined", 0.0) for k, v in sync_data.items()}

    edl_path = work / "edl.json"
    if not edl_path.exists():
        raise FileNotFoundError("Missing edl.json for revision — run initial render first")

    update_progress(cfg, job_id, "revision", 0.55)
    interpretation = apply_patch_to_file(cfg, str(edl_path), notes)
    hook_t0 = float(payload.get("hook_t0") or pick_hook_window(song, {}))
    out_main = renders / "main.mp4"

    update_progress(cfg, job_id, "render_main", 0.7)
    main_info = render_project(
        work_dir=work,
        clips_dir=clips,
        audio_path=str(audio_path),
        edl_path=edl_path,
        sync_map=sync_map,
        song_dur=float(song["duration_s"]),
        beats=song.get("beats", []),
        out_main=out_main,
        mode="main",
    )
    update_progress(cfg, job_id, "render_vertical", 0.85)
    hook_info = render_project(
        work_dir=work,
        clips_dir=clips,
        audio_path=str(audio_path),
        edl_path=edl_path,
        sync_map=sync_map,
        song_dur=float(song["duration_s"]),
        beats=song.get("beats", []),
        out_main=out_main,
        mode="vertical",
        hook_t0=hook_t0,
    )
    qa_main = run_qa(str(out_main), str(audio_path), edl_path=edl_path)
    hook_path = work / "hook_vertical.mp4"
    qa_hook = run_qa(
        str(hook_path),
        str(audio_path),
        expected_dur=30.0,
        song_offset_t=hook_t0,
        edl_path=edl_path,
    )
    if cfg.has_r2():
        upload_file(cfg, out_main, f"{r2_out}/main.mp4")
        if hook_path.exists():
            upload_file(cfg, hook_path, f"{r2_out}/hook_9x16.mp4")
        upload_file(cfg, edl_path, f"{r2_out}/edl.json")

    return {
        "job_id": job_id,
        "revision": interpretation,
        "notes": notes,
        "main": main_info,
        "hook": hook_info,
        "hook_t0": hook_t0,
        "qa_main_pass": qa_main["pass"],
        "qa_hook_pass": qa_hook["pass"],
    }


def run_job(cfg: Config, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    root = _job_dirs(cfg, job_id)
    work = root / "work"
    src = root / "src"
    clips = root / "clips"
    renders = root / "renders"

    r2_in = payload.get("r2_prefix_in", "")
    r2_out = payload.get("r2_prefix_out", f"editor/{job_id}/out")

    if payload.get("revision_notes"):
        return _revision_rerender(cfg, job_id, payload, root)

    if cfg.has_r2() and r2_in:
        download_prefix(cfg, r2_in, src)

    audio_name = payload.get("audio", "audio.mp3")
    audio_path = src / audio_name
    if not audio_path.exists():
        raise FileNotFoundError(f"Missing song audio: {audio_path}")

    update_progress(cfg, job_id, "song_analysis", 0.1)
    song = write_song_json(str(audio_path), work / "song.json")

    clip_glob = payload.get("clip_pattern", "*.mp4")
    raw_clips = sorted(src.glob(clip_glob))
    if not raw_clips and payload.get("local_clips_dir"):
        raw_clips = sorted(Path(payload["local_clips_dir"]).glob("*.mp4"))

    update_progress(cfg, job_id, "probe_normalize", 0.2)
    clip_paths: dict[str, str] = {}
    probes: dict[str, Any] = {}
    for rp in raw_clips:
        cid = rp.stem
        norm = clips / f"{cid}.mp4"
        normalize_clip(str(rp), str(norm))
        clip_paths[cid] = str(norm)
        probes[cid] = probe_summary(str(norm))

    if not clip_paths:
        raise RuntimeError("No clips found for job")

    update_progress(cfg, job_id, "shots", 0.35)
    shot_meta = analyze_all_clips(clips, work / "shots.json")

    update_progress(cfg, job_id, "sync", 0.45)
    sync_data = sync_all_clips(str(audio_path), clip_paths, work / "sync.json")

    update_progress(cfg, job_id, "vision", 0.55)
    vision = score_all(cfg, work, clip_paths, shot_meta)

    update_progress(cfg, job_id, "edl", 0.65)
    rows = auto_edl(song, sync_data, shot_meta, vision, list(clip_paths.keys()))
    issues = validate_edl_rules(rows, vision)
    write_edl(rows, work / "edl.json")
    hook_t0 = pick_hook_window(song, vision)

    sync_map = {k: v.get("refined", 0.0) for k, v in sync_data.items()}
    out_main = renders / "main.mp4"

    update_progress(cfg, job_id, "render_main", 0.75)
    main_info = render_project(
        work_dir=work,
        clips_dir=clips,
        audio_path=str(audio_path),
        edl_path=work / "edl.json",
        sync_map=sync_map,
        song_dur=float(song["duration_s"]),
        beats=song.get("beats", []),
        out_main=out_main,
        mode="main",
    )

    update_progress(cfg, job_id, "render_vertical", 0.85)
    hook_info = render_project(
        work_dir=work,
        clips_dir=clips,
        audio_path=str(audio_path),
        edl_path=work / "edl.json",
        sync_map=sync_map,
        song_dur=float(song["duration_s"]),
        beats=song.get("beats", []),
        out_main=out_main,
        mode="vertical",
        hook_t0=hook_t0,
    )

    update_progress(cfg, job_id, "qa", 0.92)
    qa_main = run_qa(str(out_main), str(audio_path), edl_path=work / "edl.json")
    write_qa_report(qa_main, work / "qa_main.json")
    hook_path = work / "hook_vertical.mp4"
    qa_hook = run_qa(
        str(hook_path),
        str(audio_path),
        expected_dur=30.0,
        song_offset_t=hook_t0,
        edl_path=work / "edl.json",
    )
    write_qa_report(qa_hook, work / "qa_hook.json")

    if cfg.has_r2():
        upload_file(cfg, out_main, f"{r2_out}/main.mp4")
        if hook_path.exists():
            upload_file(cfg, hook_path, f"{r2_out}/hook_9x16.mp4")
        upload_file(cfg, work / "edl.json", f"{r2_out}/edl.json")
        upload_file(cfg, work / "sync.json", f"{r2_out}/sync.json")

    return {
        "job_id": job_id,
        "main": main_info,
        "hook": hook_info,
        "hook_t0": hook_t0,
        "edl_issues": issues,
        "qa_main_pass": qa_main["pass"],
        "qa_hook_pass": qa_hook["pass"],
        "probes": probes,
    }


def run_job_safe(cfg: Config, job_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    try:
        return run_job(cfg, job_id, payload)
    except Exception as exc:
        log.exception("job %s failed", job_id)
        raise exc