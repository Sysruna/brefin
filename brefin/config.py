"""Environment-driven configuration for brefin (zero plaintext secrets; supports {{vault:<key>}} handles)."""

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
    api_token: str = ""
    log_only: bool = True

    # Sysruna/safedok late-binding config
    safedok_url: str = ""
    safedok_token: str = ""
    safedok_ufq_id: str = ""

    # Webhook channel
    webhook_url: str = ""
    webhook_secret: str = ""

    # SMTP email channel (password may be {{vault:<key>}})
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False

    # Telegram Bot channel (token may be {{vault:<key>}})
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    # Web Push (VAPID) channel (private key / subscription JSON may be {{vault:<key>}})
    webpush_vapid_private_key: str = ""
    webpush_vapid_subject: str = ""
    webpush_subscription_json: str = ""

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
        api_token=os.getenv("BREFIN_API_TOKEN", "").strip(),
        log_only=_as_bool(os.getenv("BREFIN_LOG_ONLY"), True),
        safedok_url=os.getenv("SAFEDOK_URL", "").strip(),
        safedok_token=os.getenv("SAFEDOK_TOKEN", "").strip(),
        safedok_ufq_id=os.getenv("SAFEDOK_UFQ_ID", "").strip(),
        webhook_url=os.getenv("BREFIN_WEBHOOK_URL", "").strip(),
        webhook_secret=os.getenv("BREFIN_WEBHOOK_SECRET", "").strip(),
        smtp_host=os.getenv("BREFIN_SMTP_HOST", "").strip(),
        smtp_port=int(os.getenv("BREFIN_SMTP_PORT", "587")),
        smtp_user=os.getenv("BREFIN_SMTP_USER", "").strip(),
        smtp_password=os.getenv("BREFIN_SMTP_PASSWORD", "").strip(),
        smtp_from=os.getenv("BREFIN_SMTP_FROM", "").strip(),
        smtp_to=os.getenv("BREFIN_SMTP_TO", "").strip(),
        smtp_use_tls=_as_bool(os.getenv("BREFIN_SMTP_USE_TLS"), True),
        smtp_use_ssl=_as_bool(os.getenv("BREFIN_SMTP_USE_SSL"), False),
        telegram_bot_token=os.getenv("BREFIN_TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("BREFIN_TELEGRAM_CHAT_ID", "").strip(),
        webpush_vapid_private_key=os.getenv("BREFIN_WEBPUSH_VAPID_PRIVATE_KEY", "").strip(),
        webpush_vapid_subject=os.getenv("BREFIN_WEBPUSH_VAPID_SUBJECT", "").strip(),
        webpush_subscription_json=os.getenv("BREFIN_WEBPUSH_SUBSCRIPTION_JSON", "").strip(),
    )
