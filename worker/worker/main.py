"""Claim and process editor jobs from Postgres."""

from __future__ import annotations

import logging
import sys
import time

from .config import Config
from .db import claim_next_job, complete_job, ensure_schema, fail_job
from .pipeline import run_job_safe

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    stream=sys.stdout,
)
log = logging.getLogger("worker.main")


def process_once(cfg: Config) -> bool:
    if not cfg.has_db():
        log.error("EDITOR_DATABASE_URL not set; idle")
        return False
    ensure_schema(cfg)
    job = claim_next_job(cfg)
    if not job:
        return False
    log.info("claimed job %s", job.id)
    try:
        result = run_job_safe(cfg, job.id, job.payload)
        complete_job(cfg, job.id, result)
        log.info("completed job %s", job.id)
    except Exception as exc:
        fail_job(cfg, job.id, str(exc))
        log.error("failed job %s: %s", job.id, exc)
    return True


def main() -> None:
    cfg = Config.from_env()
    log.info("drewdella editor worker starting (vision=%s)", cfg.vision_provider)
    if not cfg.has_db():
        log.info("no database configured; exiting (use tests or EDITOR_DATABASE_URL)")
        return
    while True:
        worked = process_once(cfg)
        if not worked:
            time.sleep(cfg.poll_interval_s)


if __name__ == "__main__":
    main()