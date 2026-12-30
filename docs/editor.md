# Music video editor (`/editor`)

Private tool for Drew to upload raw clips + a master song and get a beat-synced 16:9 music video plus a 30s 9:16 hook. Plain-English revision notes re-cut via the same pipeline used for the manual “Sorry In Advance” edit.

## Architecture

| Piece | Role |
|-------|------|
| `app/editor/` | Password-gated UI (noindex, not in sitemap) |
| `app/api/editor/*` | Auth, presigned R2 uploads, job CRUD, download URLs |
| `src/lib/editor/` | Session cookie, Neon queries, R2 signing |
| `worker/` | Python + FFmpeg job runner (analysis, sync, vision, EDL, render, QA) |
| Neon `editor_jobs` | Queue + status (`pending` → `processing` → `completed` / `failed`) |
| Cloudflare R2 | Source uploads (`editor/{jobId}/src/`) and renders (`…/out/`) |

Heavy ffmpeg/librosa work **never** runs on Vercel. Next.js only signs uploads and reads job state.

## Pipeline (worker)

1. **Probe / normalize** clips to 1920×1080 @ 30000/1001 fps  
2. **Song analysis** (librosa): BPM, beats, downbeats, sections  
3. **Sync** (audio xcorr): per-clip offset for on-set playback; b-roll when no match  
4. **Shots** + QA scores (blur, dark, shake, face-based crop hints)  
5. **Vision** (Gemini or OpenAI, cached): labels, strength, artist / mouth / focus  
6. **EDL** on beats; synced performance shots locked to offset; hook window picker  
7. **Grade + render** H.264 High CRF 17, AAC 320k; 9:16 hook  
8. **QA** duration, AV sync, black/freeze checks  
9. **Revisions** — LLM or rule patch to `edl.json`, re-render  

Reference scripts from the manual edit live in the bot store (`drewdella-mv-pipeline/`).

## Run the worker locally

```sh
cd worker
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export EDITOR_DATABASE_URL=…
export R2_ENDPOINT=… R2_ACCESS_KEY_ID=… R2_SECRET_ACCESS_KEY=… R2_BUCKET=drewdella-editor
python -m worker.main
```

### Docker

```sh
cd worker
docker build -t drewdella-editor-worker .
docker run --rm -e EDITOR_DATABASE_URL -e R2_* -e GEMINI_API_KEY drewdella-editor-worker
```

Synthetic test + unit tests:

```sh
pytest tests/test_sync.py tests/test_edl.py -q
./tests/test_e2e_docker.sh
```

## Environment variables

| Name | Where | Purpose |
|------|--------|---------|
| `EDITOR_PASSWORD` | Vercel | Login gate |
| `EDITOR_SESSION_SECRET` | Vercel | Cookie signing (optional) |
| `EDITOR_DATABASE_URL` | Vercel + worker | Neon connection |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY` | Vercel + worker | R2 API |
| `R2_EDITOR_BUCKET` | Vercel | Upload bucket name |
| `R2_BUCKET`, `R2_ENDPOINT` | Worker | Same bucket, S3 endpoint URL |
| `GEMINI_API_KEY` / `OPENAI_API_KEY` | Worker | Vision + revision LLM |
| `EDITOR_VISION_PROVIDER` | Worker | `gemini` (default) or `openai` |

Never expose tokens in `NEXT_PUBLIC_*`.

## Deployment targets

- **Vercel** (`drewdella`, team `dcldev`): Preview/Development env vars only for this MVP.  
- **Worker**: Cloudflare Containers (preferred) or Fly.io / Modal using the same `Dockerfile`. Containers need outbound R2 + Neon + model APIs.  
- **Neon project**: `drewdella-editor` (`fragrant-glitter-46057608`) — isolated from other apps.  
- **R2 bucket**: `drewdella-editor` (create in Cloudflare dashboard or API).

## Cost (rough monthly, dev/preview)

| Service | Estimate |
|---------|----------|
| Neon (free tier / small CU) | $0–5 |
| R2 storage (100–500 GB footage) | ~$1.50–7.50 |
| R2 egress (downloads) | usage-based |
| Cloudflare Container / Fly worker | ~$5–30 when always-on; scale-to-zero cheaper |
| Gemini vision (per job, batched shots) | ~$0.10–2 per full render |

## Going live for Drew

1. Create R2 bucket + API token scoped to that bucket.  
2. Set Preview env vars on Vercel; generate a strong `EDITOR_PASSWORD`.  
3. Deploy worker image with the same DB/R2/Gemini vars; keep one instance polling.  
4. Smoke-test: upload small clip set on preview `/editor`, confirm job completes and downloads work.  
5. When stable, copy env vars to Production and add production worker — **only after explicit approval** (paid compute).