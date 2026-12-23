"""Zero-secret {{vault:<key>}} late binding against Sysruna/safedok."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Callable, Optional

REF_RE = re.compile(r"^\{\{vault:([A-Za-z0-9][A-Za-z0-9_.\-/]{0,127})\}\}$")


class VaultError(RuntimeError):
    """Raised when a vault handle cannot be resolved (never includes secret text)."""


class SafedokBinder:
    """Resolves {{vault:<key>}} handles strictly in memory at outbound delivery time.

    Matches the contract used by Sysruna/wayve (`POST /v1/secrets/<key>/reveal`).
    Plain non-handle values are passed through only when explicitly provided via env.
    """

    def __init__(
        self,
        *,
        safedok_url: Optional[str] = None,
        bearer_token: Optional[str] = None,
        ufq_id: Optional[str] = None,
        resolver: Optional[Callable[[str], str]] = None,
        timeout: float = 5.0,
    ) -> None:
        self.safedok_url = (safedok_url or "").rstrip("/") or None
        self.bearer_token = bearer_token or None
        self.ufq_id = ufq_id or None
        self.resolver = resolver
        self.timeout = timeout

    @staticmethod
    def is_handle(value: Optional[str]) -> bool:
        return bool(value and REF_RE.match(value.strip()))

    def extract_key(self, key_ref: str) -> str:
        m = REF_RE.match((key_ref or "").strip())
        if not m:
            raise VaultError("Invalid vault key handle format")
        return m.group(1)

    def resolve(self, value: Optional[str], *, strict_handle: bool = False) -> Optional[str]:
        if not value:
            return None
        raw = value.strip()
        if not self.is_handle(raw):
            if strict_handle:
                raise VaultError("Credential must be a {{vault:<key>}} handle")
            return raw
        vault_key = self.extract_key(raw)
        if self.resolver is not None:
            resolved = self.resolver(vault_key)
            if not resolved:
                raise VaultError(f"Vault key '{vault_key}' unavailable")
            return resolved
        if not self.safedok_url:
            raise VaultError("safedok backend not configured for late secret binding")
        headers = {"Content-Type": "application/json", "User-Agent": "brefin/0.2.2"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        if self.ufq_id:
            headers["X-UFQ-ID"] = self.ufq_id
        req = urllib.request.Request(
            f"{self.safedok_url}/v1/secrets/{vault_key}/reveal",
            data=b"{}",
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                secret_val = data.get("value")
                if not secret_val:
                    raise VaultError(f"Vault key '{vault_key}' returned empty value")
                return str(secret_val)
        except VaultError:
            raise
        except Exception as exc:
            raise VaultError(f"Failed to resolve vault handle '{vault_key}' from safedok") from exc
