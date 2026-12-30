"""Postgres job queue for the music video editor worker."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator

import psycopg
from psycopg.rows import dict_row

from .config import Config

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS editor_jobs (
    id TEXT PRIMARY KEY,
    status TEXT NOT NULL DEFAULT 'pending',
    stage TEXT NOT NULL DEFAULT 'queued',
    progress REAL NOT NULL DEFAULT 0,
    payload JSONB NOT NULL DEFAULT '{}',
    result JSONB,
    error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS editor_jobs_status_idx ON editor_jobs(status);
"""


@dataclass
class Job:
    id: str
    status: str
    stage: str
    progress: float
    payload: dict[str, Any]


@contextmanager
def connect(cfg: Config) -> Iterator[psycopg.Connection]:
    if not cfg.database_url:
        raise RuntimeError("EDITOR_DATABASE_URL is not set")
    with psycopg.connect(cfg.database_url, row_factory=dict_row) as conn:
        yield conn


def ensure_schema(cfg: Config) -> None:
    with connect(cfg) as conn:
        conn.execute(SCHEMA_SQL)
        conn.commit()


def claim_next_job(cfg: Config) -> Job | None:
    with connect(cfg) as conn:
        with conn.transaction():
            row = conn.execute(
                """
                SELECT id, status, stage, progress, payload
                FROM editor_jobs
                WHERE status = 'pending'
                ORDER BY created_at
                FOR UPDATE SKIP LOCKED
                LIMIT 1
                """
            ).fetchone()
            if not row:
                return None
            conn.execute(
                """
                UPDATE editor_jobs
                SET status = 'processing', stage = 'claimed', progress = 0.01,
                    updated_at = NOW()
                WHERE id = %s
                """,
                (row["id"],),
            )
        payload = row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        return Job(
            id=row["id"],
            status="processing",
            stage="claimed",
            progress=float(row["progress"]),
            payload=payload or {},
        )


def update_progress(cfg: Config, job_id: str, stage: str, progress: float, extra: dict[str, Any] | None = None) -> None:
    with connect(cfg) as conn:
        if extra:
            conn.execute(
                """
                UPDATE editor_jobs
                SET stage = %s, progress = %s, payload = payload || %s::jsonb, updated_at = NOW()
                WHERE id = %s
                """,
                (stage, progress, json.dumps(extra), job_id),
            )
        else:
            conn.execute(
                """
                UPDATE editor_jobs
                SET stage = %s, progress = %s, updated_at = NOW()
                WHERE id = %s
                """,
                (stage, progress, job_id),
            )
        conn.commit()


def complete_job(cfg: Config, job_id: str, result: dict[str, Any]) -> None:
    with connect(cfg) as conn:
        conn.execute(
            """
            UPDATE editor_jobs
            SET status = 'completed', stage = 'done', progress = 1.0,
                result = %s::jsonb, updated_at = NOW()
            WHERE id = %s
            """,
            (json.dumps(result), job_id),
        )
        conn.commit()


def fail_job(cfg: Config, job_id: str, error: str) -> None:
    with connect(cfg) as conn:
        conn.execute(
            """
            UPDATE editor_jobs
            SET status = 'failed', stage = 'error', error = %s, updated_at = NOW()
            WHERE id = %s
            """,
            (error[:2000], job_id),
        )
        conn.commit()