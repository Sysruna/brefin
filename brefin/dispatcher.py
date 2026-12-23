"""Pluggable outbound dispatcher with HMAC-SHA256 webhook signing."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import urllib.request
from typing import Any

from .config import Settings

logger = logging.getLogger("brefin.dispatcher")


def sign_payload(secret: str, payload_bytes: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


class Dispatcher:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def send(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Deliver an alert or digest. Uses log-only mode unless webhook delivery is enabled."""
        body = json.dumps({"type": event_type, "payload": payload}, ensure_ascii=False).encode("utf-8")
        if self._settings.log_only or not self._settings.webhook_url:
            logger.info("brefin dry-run dispatch type=%s id=%s", event_type, payload.get("id") or payload.get("digest_id"))
            return {"delivered": True, "channel": "log", "signed": False}

        headers = {
            "Content-Type": "application/json",
            "User-Agent": "brefin/0.1",
            "X-Brefin-Event": event_type,
        }
        signed = False
        if self._settings.webhook_secret:
            headers["X-Brefin-Signature"] = sign_payload(self._settings.webhook_secret, body)
            signed = True

        req = urllib.request.Request(self._settings.webhook_url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return {"delivered": 200 <= resp.status < 300, "channel": "webhook", "status": resp.status, "signed": signed}
