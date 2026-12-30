"""Parse human notes into EDL patches via LLM or rules fallback."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from .config import Config
from .edl import EDLRow, load_edl


def _rule_based_patch(notes: str, rows: list[EDLRow]) -> list[EDLRow]:
    patched = list(rows)
    lower = notes.lower()
    m = re.search(r"hook\s*(?:at|@|start)?\s*([\d.]+)", lower)
    if m and patched:
        t0 = float(m.group(1))
        patched[0] = EDLRow(song_t=t0, clip=patched[0].clip, in_point=patched[0].in_point, crop_x=patched[0].crop_x)
    if "faster" in lower:
        for i, r in enumerate(patched):
            if i > 0:
                patched[i] = EDLRow(song_t=r.song_t * 0.98, clip=r.clip, in_point=r.in_point, crop_x=r.crop_x)
    if "no night" in lower or "less night" in lower:
        patched = [r for r in patched if "5738" not in r.clip] or patched
    return patched


def _llm_patch(cfg: Config, notes: str, rows: list[EDLRow]) -> list[EDLRow]:
    if not cfg.openai_api_key:
        return _rule_based_patch(notes, rows)
    payload = {
        "model": "gpt-4o-mini",
        "messages": [
            {
                "role": "system",
                "content": (
                    "You edit a music video EDL JSON array. Each item has song_t, clip, in_point, crop_x. "
                    "Apply the director notes. Reply with JSON array only."
                ),
            },
            {
                "role": "user",
                "content": json.dumps({"notes": notes, "edl": [r.__dict__ for r in rows]}),
            },
        ],
        "temperature": 0.2,
    }
    headers = {"Authorization": f"Bearer {cfg.openai_api_key}"}
    with httpx.Client(timeout=60.0) as client:
        r = client.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload)
        r.raise_for_status()
        text = r.json()["choices"][0]["message"]["content"]
    raw = json.loads(text.strip().strip("`").replace("json\n", ""))
    return [EDLRow(**row) for row in raw]


def revise_edl(cfg: Config, edl_path: str, notes: str, use_llm: bool = True) -> list[EDLRow]:
    rows = load_edl(edl_path)
    if use_llm and (cfg.openai_api_key or cfg.gemini_api_key):
        try:
            return _llm_patch(cfg, notes, rows)
        except Exception:
            pass
    return _rule_based_patch(notes, rows)


def apply_patch_to_file(cfg: Config, edl_path: str, notes: str) -> dict[str, Any]:
    new_rows = revise_edl(cfg, edl_path, notes)
    from pathlib import Path

    from .edl import write_edl

    write_edl(new_rows, edl_path)
    return {"rows": len(new_rows), "notes_len": len(notes)}