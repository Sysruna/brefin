# SPDX-License-Identifier: Apache-2.0
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from brefin.app import create_app
from brefin.config import Settings


class TestBrefinRFC001(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = Settings(
            db_path=str(Path(self.tmp.name) / "brefin.db"),
            api_token="",
            dedup_window_seconds=3600,
            quiet_hours_enabled=True,
            quiet_start_hour=0,
            quiet_end_hour=23,
        )
        self.client = TestClient(create_app(settings=cfg))

    def tearDown(self):
        self.tmp.cleanup()

    def test_manifest_mcp_and_zero_leak_share_request(self):
        r = self.client.get("/.well-known/sysruna-service.json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["layer"], "notifications")

        r = self.client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "server/discover"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["result"]["protocolVersion"], "2026-07-28")

        # Extra sensitive fields must be silently stripped (Invariant I4)
        payload = {
            "request_id": "shreq_br00001",
            "owner_id": "usr_owner",
            "target_room_id": "rm_ext00001",
            "target_room_title": "External Squad",
            "kind": "share_approval",
            "urgent": True,
            "source_room_id": "rm_secret_personal",
            "proposed_payload": "TOP SECRET TOKEN",
        }
        r1 = self.client.post("/v1/notifications/share-request", json=payload)
        self.assertEqual(r1.status_code, 200)
        self.assertTrue(r1.json()["zero_leak"])
        self.assertEqual(r1.json()["status"], "accepted")

        # Dedup on second call with same request_id
        r2 = self.client.post("/v1/notifications/share-request", json=payload)
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["status"], "deduplicated")

        # Verify stored event does NOT contain secret text or source room
        ev_dump = str(self.client.get("/v1/events").json())
        self.assertNotIn("rm_secret_personal", ev_dump)
        self.assertNotIn("TOP SECRET TOKEN", ev_dump)


if __name__ == "__main__":
    unittest.main()
