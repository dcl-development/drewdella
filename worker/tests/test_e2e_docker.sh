#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "Building worker image..."
docker build -t drewdella-mv-worker:test .

echo "Running unit tests inside container..."
docker run --rm drewdella-mv-worker:test python -m pytest tests/test_sync.py tests/test_edl.py -q

echo "Generating synthetic assets and running sync smoke test..."
docker run --rm -v "$ROOT/test_assets:/tmp/assets" drewdella-mv-worker:test bash -lc '
  python scripts/generate_test_assets.py --out /tmp/assets
  python - <<PY
from pathlib import Path
from worker.sync_detect import sync_all_clips
meta = Path("/tmp/assets/known_offset.txt").read_text()
expected = float(meta.strip().split("=")[1])
out = sync_all_clips(
    "/tmp/assets/src/audio.mp3",
    {"clipA": "/tmp/assets/src/clipA.mp4"},
    "/tmp/assets/work/sync.json",
)
got = out["clipA"]["refined"]
assert abs(got - expected) < 0.15, f"sync {got} vs expected {expected}"
print("sync ok", got)
PY
'

echo "E2E docker checks passed."