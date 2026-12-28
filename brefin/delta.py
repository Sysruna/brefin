# SPDX-License-Identifier: Apache-2.0
"""Zero-token SHA-256 state-delta detector for event-driven worker wakeup."""
from __future__ import annotations
import hashlib, json
from typing import Any

class StateDeltaTracker:
    def __init__(self) -> None:
        self._digests: dict[str, str] = {}

    def observe(self, stream_id: str, state: Any) -> dict[str, Any]:
        digest = "sha256:" + hashlib.sha256(json.dumps(state, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()
        prev = self._digests.get(stream_id)
        changed = prev != digest
        self._digests[stream_id] = digest
        return {"streamId": stream_id, "digest": digest, "changed": changed, "wakeWorker": changed}
