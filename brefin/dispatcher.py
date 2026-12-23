"""Multi-channel outbound dispatcher with safedok late binding and per-channel fault isolation."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import smtplib
import urllib.request
from email.message import EmailMessage
from typing import Any, Callable

from .config import Settings
from .vault import SafedokBinder, VaultError

logger = logging.getLogger("brefin.dispatcher")


def sign_payload(secret: str, payload_bytes: bytes) -> str:
    digest = hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def format_brief_text(event_type: str, payload: dict[str, Any]) -> tuple[str, str]:
    """Build a concise (subject, body) pair for email, Telegram, and Web Push."""
    if event_type == "digest":
        count = payload.get("event_count", 0)
        suppressed = payload.get("suppressed_total", 0)
        subject = f"[brefin digest] {count} alerts ({suppressed} suppressed)"
        lines = [subject, ""]
        for source, items in (payload.get("sources") or {}).items():
            lines.append(f"[{source}]")
            for it in items:
                sup = it.get("suppressed_count", 0)
                suffix = f" (+{sup} dup)" if sup else ""
                lines.append(f"- ({it.get('severity', 'info')}) {it.get('title', '')}{suffix}")
                if it.get("url"):
                    lines.append(f"  {it['url']}")
        return subject, "\n".join(lines)[:3800]

    sev = str(payload.get("severity", "info")).upper()
    src = payload.get("source", "agent")
    title = payload.get("title", "Notification")
    subject = f"[brefin:{sev}] [{src}] {title}"
    lines = [subject]
    if payload.get("body"):
        lines.append("")
        lines.append(str(payload["body"]))
    if payload.get("url"):
        lines.append("")
        lines.append(str(payload["url"]))
    if payload.get("escalate_to"):
        lines.append(f"\nEscalation hint: {payload['escalate_to']}")
    return subject[:180], "\n".join(lines)[:3800]


class Dispatcher:
    def __init__(
        self,
        settings: Settings,
        *,
        binder: SafedokBinder | None = None,
        http_poster: Callable[[str, bytes, dict[str, str]], int] | None = None,
        smtp_sender: Callable[[EmailMessage, Settings, str | None], None] | None = None,
        webpush_sender: Callable[[dict[str, Any], str, str, str], None] | None = None,
    ) -> None:
        self._settings = settings
        self._binder = binder or SafedokBinder(
            safedok_url=settings.safedok_url or None,
            bearer_token=settings.safedok_token or None,
            ufq_id=settings.safedok_ufq_id or None,
        )
        self._http_poster = http_poster or self._default_http_post
        self._smtp_sender = smtp_sender or self._default_smtp_send
        self._webpush_sender = webpush_sender

    @staticmethod
    def _default_http_post(url: str, body: bytes, headers: dict[str, str]) -> int:
        req = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return int(resp.status)

    @staticmethod
    def _default_smtp_send(msg: EmailMessage, cfg: Settings, password: str | None) -> None:
        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=10) as client:
                if cfg.smtp_user and password:
                    client.login(cfg.smtp_user, password)
                client.send_message(msg)
        else:
            with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10) as client:
                if cfg.smtp_use_tls:
                    client.starttls()
                if cfg.smtp_user and password:
                    client.login(cfg.smtp_user, password)
                client.send_message(msg)

    def configured_channels(self) -> list[str]:
        cfg = self._settings
        if cfg.log_only:
            return ["log"]
        channels: list[str] = []
        if cfg.webhook_url:
            channels.append("webhook")
        if cfg.smtp_host and cfg.smtp_to:
            channels.append("smtp")
        if cfg.telegram_bot_token and cfg.telegram_chat_id:
            channels.append("telegram")
        if cfg.webpush_vapid_private_key and cfg.webpush_subscription_json:
            channels.append("webpush")
        return channels or ["log"]

    def _send_webhook(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps({"type": event_type, "payload": payload}, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "User-Agent": "brefin/0.2.2",
            "X-Brefin-Event": event_type,
        }
        secret = self._binder.resolve(self._settings.webhook_secret)
        signed = False
        if secret:
            headers["X-Brefin-Signature"] = sign_payload(secret, body)
            signed = True
        status = self._http_poster(self._settings.webhook_url, body, headers)
        return {"channel": "webhook", "delivered": 200 <= status < 300, "status": status, "signed": signed}

    def _send_smtp(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self._settings
        subject, text = format_brief_text(event_type, payload)
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = cfg.smtp_from or cfg.smtp_user or "brefin@localhost"
        msg["To"] = cfg.smtp_to
        msg.set_content(text)
        password = self._binder.resolve(cfg.smtp_password)
        self._smtp_sender(msg, cfg, password)
        return {"channel": "smtp", "delivered": True}

    def _send_telegram(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self._settings
        token = self._binder.resolve(cfg.telegram_bot_token)
        if not token:
            raise VaultError("Telegram bot token unavailable")
        _, text = format_brief_text(event_type, payload)
        body = json.dumps(
            {
                "chat_id": cfg.telegram_chat_id,
                "text": text,
                "disable_web_page_preview": True,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        try:
            status = self._http_poster(url, body, {"Content-Type": "application/json", "User-Agent": "brefin/0.2.2"})
        except Exception:
            # Never propagate raw exception text that might contain the bot token URL.
            raise RuntimeError("Telegram delivery failed") from None
        return {"channel": "telegram", "delivered": 200 <= status < 300, "status": status}

    def _send_webpush(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        cfg = self._settings
        private_key = self._binder.resolve(cfg.webpush_vapid_private_key)
        sub_raw = self._binder.resolve(cfg.webpush_subscription_json)
        if not private_key or not sub_raw:
            raise VaultError("Web Push VAPID key or subscription unavailable")
        sub_info = json.loads(sub_raw)
        subject, text = format_brief_text(event_type, payload)
        push_data = json.dumps({"title": subject, "body": text[:240], "type": event_type}, ensure_ascii=False)
        claims_sub = cfg.webpush_vapid_subject or "mailto:space@sysruna.com"
        if self._webpush_sender is not None:
            self._webpush_sender(sub_info, push_data, private_key, claims_sub)
            return {"channel": "webpush", "delivered": True}
        try:
            from pywebpush import webpush  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Optional dependency 'pywebpush' is not installed") from exc
        webpush(
            subscription_info=sub_info,
            data=push_data,
            vapid_private_key=private_key,
            vapid_claims={"sub": claims_sub},
            timeout=10,
        )
        return {"channel": "webpush", "delivered": True}

    def send(self, event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
        """Fan out across configured channels; one failing channel never blocks others."""
        channels = self.configured_channels()
        if channels == ["log"]:
            logger.info("brefin dry-run dispatch type=%s id=%s", event_type, payload.get("id") or payload.get("digest_id"))
            return {"delivered": True, "channel": "log", "signed": False, "results": [{"channel": "log", "delivered": True}]}

        handlers = {
            "webhook": self._send_webhook,
            "smtp": self._send_smtp,
            "telegram": self._send_telegram,
            "webpush": self._send_webpush,
        }
        results: list[dict[str, Any]] = []
        any_ok = False
        for ch in channels:
            try:
                res = handlers[ch](event_type, payload)
                results.append(res)
                if res.get("delivered"):
                    any_ok = True
            except Exception as exc:
                logger.warning("brefin dispatch failed channel=%s err=%s", ch, type(exc).__name__)
                results.append({"channel": ch, "delivered": False, "error": str(exc)[:140]})
        return {
            "delivered": any_ok,
            "channel": channels[0] if len(channels) == 1 else "multi",
            "signed": any(r.get("signed") for r in results),
            "results": results,
        }
