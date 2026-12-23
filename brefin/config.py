"""Environment-driven configuration for brefin (zero plaintext secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Settings:
    db_path: str = ":memory:"
    dedup_window_seconds: int = 3600
    quiet_hours_enabled: bool = False
    quiet_start_hour: int = 23
    quiet_end_hour: int = 7
    timezone: str = "Asia/Seoul"
    webhook_url: str = ""
    webhook_secret: str = ""
    api_token: str = ""
    log_only: bool = True

    @property
    def tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(self.timezone)
        except Exception:
            return ZoneInfo("UTC")


def _as_bool(raw: str | None, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def load_settings() -> Settings:
    return Settings(
        db_path=os.getenv("BREFIN_DB_PATH", ":memory:"),
        dedup_window_seconds=max(1, int(os.getenv("BREFIN_DEDUP_WINDOW_SECONDS", "3600"))),
        quiet_hours_enabled=_as_bool(os.getenv("BREFIN_QUIET_HOURS_ENABLED"), False),
        quiet_start_hour=int(os.getenv("BREFIN_QUIET_START_HOUR", "23")) % 24,
        quiet_end_hour=int(os.getenv("BREFIN_QUIET_END_HOUR", "7")) % 24,
        timezone=os.getenv("BREFIN_TIMEZONE", "Asia/Seoul"),
        webhook_url=os.getenv("BREFIN_WEBHOOK_URL", "").strip(),
        webhook_secret=os.getenv("BREFIN_WEBHOOK_SECRET", "").strip(),
        api_token=os.getenv("BREFIN_API_TOKEN", "").strip(),
        log_only=_as_bool(os.getenv("BREFIN_LOG_ONLY"), True),
    )
