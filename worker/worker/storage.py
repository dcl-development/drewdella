"""Cloudflare R2 download/upload via boto3 S3 API."""

from __future__ import annotations

from pathlib import Path

import boto3
from botocore.config import Config as BotoConfig

from .config import Config


def _client(cfg: Config):
    return boto3.client(
        "s3",
        endpoint_url=cfg.r2_endpoint,
        aws_access_key_id=cfg.r2_access_key_id,
        aws_secret_access_key=cfg.r2_secret_access_key,
        config=BotoConfig(signature_version="s3v4"),
        region_name="auto",
    )


def download_prefix(cfg: Config, prefix: str, dest_dir: Path) -> list[str]:
    if not cfg.has_r2():
        raise RuntimeError("R2 is not configured")
    dest_dir.mkdir(parents=True, exist_ok=True)
    client = _client(cfg)
    keys: list[str] = []
    paginator = client.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=cfg.r2_bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            key = obj["Key"]
            if key.endswith("/"):
                continue
            rel = key[len(prefix) :].lstrip("/")
            local = dest_dir / rel
            local.parent.mkdir(parents=True, exist_ok=True)
            client.download_file(cfg.r2_bucket, key, str(local))
            keys.append(str(local))
    return keys


def upload_file(cfg: Config, local_path: Path, key: str) -> str:
    if not cfg.has_r2():
        raise RuntimeError("R2 is not configured")
    client = _client(cfg)
    client.upload_file(str(local_path), cfg.r2_bucket, key)
    return key


def upload_tree(cfg: Config, local_dir: Path, key_prefix: str) -> list[str]:
    uploaded: list[str] = []
    for p in local_dir.rglob("*"):
        if p.is_file():
            rel = p.relative_to(local_dir).as_posix()
            k = f"{key_prefix.rstrip('/')}/{rel}"
            upload_file(cfg, p, k)
            uploaded.append(k)
    return uploaded