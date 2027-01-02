# Drew Della music video editor worker

Python worker for automated music-video editing: song analysis, per-clip sync, shot/vision scoring, EDL generation, render (16:9 + 9:16 hook), and QA.

## Stack

- Python 3.12, FFmpeg, librosa, OpenCV (headless), psycopg, boto3 (R2)
- Video: **1920×1080**, **30000/1001** fps, **CRF 17**, **AAC 320k**
- Audio analysis: **22050 Hz** (song), **8000 Hz** (sync xcorr)

## Layout

```
worker/
  requirements.txt
  Dockerfile
  worker/          # Python package
  tests/
  scripts/
```

Entry point: `python -m worker.main`

## Environment

| Variable | Purpose |
|----------|---------|
| `EDITOR_DATABASE_URL` | Neon/Postgres URL for `editor_jobs` queue |
| `R2_ENDPOINT`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | Asset I/O |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | Vision scoring |
| `EDITOR_VISION_PROVIDER` | `gemini` (default) or `openai` |
| `EDITOR_WORK_ROOT` | Local work dir (default `/tmp/editor-work`) |
| `EDITOR_POLL_INTERVAL_S` | Job poll interval (default `5`) |

Without API keys, vision falls back to heuristics from shot metadata.

## Job payload (JSON)

```json
{
  "r2_prefix_in": "jobs/abc/src/",
  "r2_prefix_out": "jobs/abc/out/",
  "audio": "audio.mp3",
  "clip_pattern": "*.mp4"
}
```

Stages: song → probe/normalize → shots → sync → vision → EDL → render → QA → optional R2 upload.

## Local dev

```bash
cd worker
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest tests/test_sync.py tests/test_edl.py -q
python scripts/generate_test_assets.py --out test_assets
```

## Docker E2E

```bash
chmod +x tests/test_e2e_docker.sh
./tests/test_e2e_docker.sh
```

Builds the image, runs unit tests, generates synthetic clips, and checks sync offset within ~150 ms of the known injection.

## Database schema

Created automatically on startup (`worker.db.ensure_schema`):

- `editor_jobs(id, status, stage, progress, payload, result, error, …)`

Statuses: `pending` → `processing` → `completed` / `failed`.