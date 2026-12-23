"""Deterministic fingerprint deduplication and quiet-hours routing."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from zoneinfo import ZoneInfo

_WHITESPACE_RE = re.compile(r"\s+")
_TRACKING_PARAMS = frozenset(
    {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "ref", "fbclid", "gclid"}
)
_DIGIT_RUN_RE = re.compile(r"\b\d{4,}\b")
_SECRET_RE = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._\-]+|(?:api[_-]?key|token|secret|password)\s*[=:]\s*[^\s,;\"']+)"
)

SEVERITY_ORDER = {"info": 10, "warn": 20, "critical": 30}


def scrub_sensitive(text: str) -> str:
    """Prevent accidental credential/token leakage in stored alerts or logs."""
    if not text:
        return ""
    return _SECRET_RE.sub("[REDACTED]", text)


def normalize_text(text: str) -> str:
    clean = _WHITESPACE_RE.sub(" ", (text or "").strip().lower())
    # Collapse long numeric IDs/timestamps so repeated alerts map consistently.
    return _DIGIT_RUN_RE.sub("#", clean)


def canonicalize_url(url: str | None) -> str:
    if not url:
        return ""
    parts = urlsplit(url.strip())
    if not parts.scheme or not parts.netloc:
        return ""
    q = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False) if k.lower() not in _TRACKING_PARAMS]
    q.sort()
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme.lower(), parts.netloc.lower(), path, urlencode(q), ""))


def compute_fingerprint(
    source: str,
    title: str,
    url: str | None = None,
    dedup_key: str | None = None,
) -> str:
    """Build a deterministic SHA-256 fingerprint for deduplication windowing."""
    if dedup_key and dedup_key.strip():
        basis = f"explicit|{source.strip().lower()}|{dedup_key.strip()}"
    else:
        basis = "|".join(
            [
                "auto",
                normalize_text(source),
                normalize_text(title),
                canonicalize_url(url),
            ]
        )
    return hashlib.sha256(basis.encode("utf-8")).hexdigest()[:32]


def is_quiet_hour(now_utc: datetime, tz: ZoneInfo, start_hour: int, end_hour: int) -> bool:
    """Check whether local hour falls inside [start_hour, end_hour) (supports overnight wrap)."""
    local_hour = now_utc.astimezone(tz).hour
    if start_hour == end_hour:
        return False
    if start_hour < end_hour:
        return start_hour <= local_hour < end_hour
    # Overnight window (e.g. 23 -> 07)
    return local_hour >= start_hour or local_hour < end_hour


def decide_route(
    severity: str,
    is_duplicate: bool,
    quiet_enabled: bool,
    now_utc: datetime,
    tz: ZoneInfo,
    quiet_start: int,
    quiet_end: int,
) -> str:
    """Return one of: 'suppressed', 'deliver_now', 'queued_digest'."""
    if is_duplicate:
        return "suppressed"
    sev = severity.lower()
    if sev == "critical":
        return "deliver_now"
    if quiet_enabled and is_quiet_hour(now_utc, tz, quiet_start, quiet_end):
        return "queued_digest"
    if sev == "info":
        return "queued_digest"
    return "deliver_now"
