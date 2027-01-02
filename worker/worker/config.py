from __future__ import annotations

import os
from dataclasses import dataclass


def _opt(name: str, default: str | None = None) -> str | None:
    v = os.environ.get(name)
    if v is None or v == "":
        return default
    return v


@dataclass(frozen=True)
class Config:
    r2_endpoint: str | None
    r2_access_key_id: str | None
    r2_secret_access_key: str | None
    r2_bucket: str | None
    database_url: str | None
    gemini_api_key: str | None
    openai_api_key: str | None
    vision_provider: str
    poll_interval_s: float
    work_root: str

    @classmethod
    def from_env(cls) -> Config:
        provider = (_opt("EDITOR_VISION_PROVIDER", "gemini") or "gemini").lower()
        return cls(
            r2_endpoint=_opt("R2_ENDPOINT"),
            r2_access_key_id=_opt("R2_ACCESS_KEY_ID"),
            r2_secret_access_key=_opt("R2_SECRET_ACCESS_KEY"),
            r2_bucket=_opt("R2_BUCKET"),
            database_url=_opt("EDITOR_DATABASE_URL"),
            gemini_api_key=_opt("GEMINI_API_KEY"),
            openai_api_key=_opt("OPENAI_API_KEY"),
            vision_provider=provider,
            poll_interval_s=float(_opt("EDITOR_POLL_INTERVAL_S", "5") or "5"),
            work_root=_opt("EDITOR_WORK_ROOT", "/tmp/editor-work") or "/tmp/editor-work",
        )

    def has_r2(self) -> bool:
        return bool(
            self.r2_endpoint
            and self.r2_access_key_id
            and self.r2_secret_access_key
            and self.r2_bucket
        )

    def has_db(self) -> bool:
        return bool(self.database_url)

    def vision_api_available(self) -> bool:
        if self.vision_provider == "openai":
            return bool(self.openai_api_key)
        return bool(self.gemini_api_key)