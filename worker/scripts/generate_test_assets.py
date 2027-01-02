#!/usr/bin/env python3
"""Generate synthetic song + clip with known sync offset for local testing."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

# Known offset: clip audio event is TRUE_OFFSET seconds BEFORE the same event in the song
# (i.e. song_time = clip_time + TRUE_OFFSET when aligned)
TRUE_OFFSET = 2.75
FPS = "30000/1001"


def run(cmd: list[str]) -> None:
    subprocess.run(cmd, check=True)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("test_assets"))
    args = p.parse_args()
    out = args.out
    src = out / "src"
    src.mkdir(parents=True, exist_ok=True)

    song = src / "audio.mp3"
    # Beeps at 3s and 8s on a quiet bed
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=12",
            "-f",
            "lavfi",
            "-i",
            "aevalsrc=0:duration=12",
            "-filter_complex",
            "[0][1]amix=inputs=2[v];"
            "[v]volume=0.2,asplit=2[a][b];"
            "[a]adelay=3000|3000[beep1];"
            "[b]adelay=8000|8000[beep2];"
            "[beep1][beep2]amix=inputs=2",
            "-ar",
            "48000",
            str(song),
        ]
    )

    clip = src / "clipA.mp4"
    # Video slate + audio with beeps shifted so sync offset ~= TRUE_OFFSET
    delay_ms = int((3.0 - TRUE_OFFSET) * 1000)
    run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"testsrc=duration=8:size=1280x720:rate={FPS}",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:duration=8",
            "-filter_complex",
            f"[1]adelay={delay_ms}|{delay_ms},volume=0.4[a]",
            "-map",
            "0:v",
            "-map",
            "[a]",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            FPS,
            "-c:a",
            "aac",
            str(clip),
        ]
    )

    meta = out / "known_offset.txt"
    meta.write_text(f"TRUE_OFFSET={TRUE_OFFSET}\n")
    print(f"Wrote {song} and {clip}; expected song_offset ≈ {TRUE_OFFSET}")


if __name__ == "__main__":
    main()