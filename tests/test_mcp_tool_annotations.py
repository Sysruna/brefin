# SPDX-License-Identifier: Apache-2.0
"""Per-tool tests for brefin MCP tool annotations (brefin.app.MCP_TOOLS).

Each of the four brefin MCP tools declares the four MCP boolean hints
(readOnlyHint, destructiveHint, idempotentHint, openWorldHint). These tests
pin the declared hints and check them against what the handlers actually do.
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from brefin.app import create_app
from brefin.config import Settings

ANNOTATION_KEYS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")

# Verified against the handlers in brefin/app.py:
# - brefin_ingest_event   : inserts an event or increments suppressed_count; deliver_now
#                           fans out through Dispatcher (SMTP/Telegram/Web Push/webhook).
# - brefin_list_events    : SELECT only.
# - brefin_flush_digest   : writes a digest row and marks queued events; POST
#                           /v1/digests/flush also dispatches the digest externally.
# - brefin_stats          : SELECT counters only.
EXPECTED_ANNOTATIONS = {
    "brefin_ingest_event": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "brefin_list_events": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
    "brefin_flush_digest": {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": True,
    },
    "brefin_stats": {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    },
}


class FakeClock:
    def __init__(self, dt: datetime) -> None:
        self.dt = dt

    def __call__(self) -> datetime:
        return self.dt


class TestMcpToolAnnotations(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app(settings=Settings(api_token="")))

    # -- helpers -----------------------------------------------------------
    def _tools(self) -> list[dict]:
        res = self.client.get("/mcp/tools")
        self.assertEqual(res.status_code, 200)
        return res.json()["tools"]

    def _by_name(self) -> dict[str, dict]:
        return {t["name"]: t for t in self._tools()}

    def _call(self, name: str, arguments: dict | None = None) -> dict:
        res = self.client.post("/mcp/call", json={"name": name, "arguments": arguments or {}})
        self.assertEqual(res.status_code, 200, res.text)
        return res.json()["result"]

    def _rpc_tools_call(self, name: str, arguments: dict | None = None) -> dict:
        res = self.client.post(
            "/mcp",
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments or {}},
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertNotIn("error", body)
        return body["result"]

    # -- discovery & declaration ------------------------------------------
    def test_every_brefin_mcp_tool_declares_the_four_boolean_hints(self) -> None:
        tools = self._tools()
        names = [t["name"] for t in tools]
        self.assertEqual(len(tools), 4)
        self.assertEqual(set(names), set(EXPECTED_ANNOTATIONS))

        for tool in tools:
            with self.subTest(tool=tool["name"]):
                self.assertTrue(tool.get("description"))
                self.assertIsInstance(tool.get("inputSchema"), dict)
                annotations = tool.get("annotations")
                self.assertIsInstance(annotations, dict)
                self.assertEqual(set(annotations), set(ANNOTATION_KEYS))
                for key in ANNOTATION_KEYS:
                    # Strict bool: MCP hints must be JSON booleans, not ints/strings.
                    self.assertIs(type(annotations[key]), bool)

    def test_tool_annotations_match_verified_handler_behaviour(self) -> None:
        by_name = self._by_name()
        for name, expected in EXPECTED_ANNOTATIONS.items():
            with self.subTest(tool=name):
                self.assertEqual(by_name[name]["annotations"], expected)

    def test_tools_list_and_server_discover_expose_the_same_annotated_tools(self) -> None:
        listed = self.client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        ).json()["result"]["tools"]
        discovered = self.client.post(
            "/mcp", json={"jsonrpc": "2.0", "id": 2, "method": "server/discover"}
        ).json()["result"]["tools"]

        self.assertEqual(listed, self._tools())
        self.assertEqual(discovered, self._tools())
        for tool in listed:
            self.assertEqual(tool["annotations"], EXPECTED_ANNOTATIONS[tool["name"]])

    # -- per-tool dispatch & behaviour ------------------------------------
    def test_brefin_ingest_event_dispatch_mutates_state_and_dispatches_externally(self) -> None:
        annotations = self._by_name()["brefin_ingest_event"]["annotations"]
        self.assertFalse(annotations["readOnlyHint"])

        # Write path: ingest persists a new event (readOnlyHint=false).
        r1 = self._call("brefin_ingest_event", {"source": "runa", "severity": "info", "title": "Disk warm"})
        self.assertEqual(r1["status"], "accepted")
        self.assertEqual(r1["route"], "queued_digest")
        self.assertEqual(self._call("brefin_stats")["events_total"], 1)

        # Not idempotent: a repeat within the dedup window still changes state
        # (suppressed_count is incremented).
        r2 = self._call("brefin_ingest_event", {"source": "runa", "severity": "info", "title": "Disk warm"})
        self.assertEqual(r2["status"], "deduplicated")
        self.assertEqual(r2["event"]["suppressed_count"], 1)

        # Open world: deliver_now fans the alert out through the Dispatcher.
        r3 = self._call(
            "brefin_ingest_event",
            {
                "source": "ereon",
                "severity": "critical",
                "title": "Service down",
                "escalate_to": "knokup",
            },
        )
        self.assertEqual(r3["route"], "deliver_now")
        self.assertTrue(r3["dispatched"])
        self.assertEqual(r3["dispatch"]["channel"], "log")  # default log_only dry-run channel
        self.assertEqual(self._call("brefin_stats")["events_total"], 2)

    def test_brefin_list_events_dispatch_is_read_only_and_repeatable(self) -> None:
        annotations = self._by_name()["brefin_list_events"]["annotations"]
        self.assertTrue(annotations["readOnlyHint"])
        self.assertTrue(annotations["idempotentHint"])

        self._call("brefin_ingest_event", {"source": "runa", "severity": "info", "title": "First"})
        self._call("brefin_ingest_event", {"source": "syncdok", "severity": "warn", "title": "Second"})
        before = self._call("brefin_stats")

        first = self._call("brefin_list_events", {"limit": 10})
        second = self._call("brefin_list_events", {"limit": 10})
        self.assertEqual(first, second)
        self.assertEqual(first["count"], 2)

        # Filters are applied and still leave state untouched.
        filtered = self._call("brefin_list_events", {"source": "syncdok"})
        self.assertEqual([e["title"] for e in filtered["events"]], ["Second"])
        by_sev = self._call("brefin_list_events", {"severity": "warn"})
        self.assertEqual([e["title"] for e in by_sev["events"]], ["Second"])

        # JSON-RPC tools/call dispatch reaches the same handler.
        via_rpc = self._rpc_tools_call("brefin_list_events", {"limit": 10})
        self.assertFalse(via_rpc["isError"])
        self.assertIn("'count': 2", via_rpc["content"][0]["text"])

        self.assertEqual(self._call("brefin_stats"), before)

    def test_brefin_flush_digest_dispatch_coalesces_queue_once(self) -> None:
        annotations = self._by_name()["brefin_flush_digest"]["annotations"]
        self.assertFalse(annotations["readOnlyHint"])
        self.assertFalse(annotations["idempotentHint"])

        # Quiet-hours queue: warn during quiet hours routes to queued_digest.
        clk = FakeClock(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc))  # 00:00 KST
        cfg = Settings(api_token="", quiet_hours_enabled=True, quiet_start_hour=23, quiet_end_hour=7)
        client = TestClient(create_app(settings=cfg, clock=clk))

        seed = client.post(
            "/mcp/call",
            json={
                "name": "brefin_ingest_event",
                "arguments": {"source": "runa", "severity": "warn", "title": "CPU spike"},
            },
        )
        self.assertEqual(seed.json()["result"]["route"], "queued_digest")

        # First flush consumes the queue and writes a digest (readOnlyHint=false).
        first = client.post("/mcp/call", json={"name": "brefin_flush_digest", "arguments": {}}).json()["result"]
        self.assertTrue(first["flushed"])
        self.assertEqual(first["digest"]["event_count"], 1)

        # Not idempotent: the queue is now empty, so a repeat is a no-op result.
        second = client.post("/mcp/call", json={"name": "brefin_flush_digest", "arguments": {}}).json()["result"]
        self.assertFalse(second["flushed"])
        self.assertIsNone(second["digest"])

        stats = client.post("/mcp/call", json={"name": "brefin_stats", "arguments": {}}).json()["result"]
        self.assertEqual(stats["digests_total"], 1)
        self.assertEqual(stats["queued_for_digest"], 0)
        events = client.post("/mcp/call", json={"name": "brefin_list_events", "arguments": {}}).json()["result"]
        self.assertTrue(all(e["digest_id"] for e in events["events"]))

        # Open world: the HTTP flush path ships the digest through the Dispatcher.
        client.post(
            "/mcp/call",
            json={
                "name": "brefin_ingest_event",
                "arguments": {"source": "runa", "severity": "warn", "title": "CPU spike 2"},
            },
        )
        flushed = client.post("/v1/digests/flush").json()
        self.assertTrue(flushed["flushed"])
        self.assertEqual(flushed["dispatch"]["channel"], "log")
        self.assertTrue(flushed["dispatch"]["delivered"])

        via_rpc = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "brefin_flush_digest", "arguments": {}}},
        ).json()["result"]
        self.assertFalse(via_rpc["isError"])
        self.assertIn("'flushed': False", via_rpc["content"][0]["text"])

    def test_brefin_stats_dispatch_is_read_only_and_repeatable(self) -> None:
        annotations = self._by_name()["brefin_stats"]["annotations"]
        self.assertTrue(annotations["readOnlyHint"])
        self.assertTrue(annotations["idempotentHint"])

        first = self._call("brefin_stats")
        second = self._call("brefin_stats")
        self.assertEqual(first, second)
        self.assertEqual(
            set(first),
            {"events_total", "suppressed_total", "queued_for_digest", "feeds_enabled", "digests_total"},
        )

        # Same counters via HTTP and through JSON-RPC tools/call; nothing mutates.
        self.assertEqual(self.client.get("/v1/stats").json(), first)
        via_rpc = self._rpc_tools_call("brefin_stats")
        self.assertFalse(via_rpc["isError"])
        self.assertIn("'events_total': 0", via_rpc["content"][0]["text"])
        self.assertEqual(self._call("brefin_stats"), first)

    def test_tools_call_dispatches_all_four_tool_names(self) -> None:
        calls = {
            "brefin_ingest_event": {"source": "runa", "severity": "info", "title": "rpc event"},
            "brefin_list_events": {"limit": 5},
            "brefin_flush_digest": {},
            "brefin_stats": {},
        }
        self.assertEqual(set(calls), set(EXPECTED_ANNOTATIONS))
        for name, arguments in calls.items():
            with self.subTest(tool=name):
                res = self._rpc_tools_call(name, arguments)
                self.assertFalse(res["isError"])
                self.assertEqual(res["content"][0]["type"], "text")
                self.assertTrue(res["content"][0]["text"])

        # Unknown tool names are still rejected with an RFC 9457 problem response.
        bad = self.client.post("/mcp/call", json={"name": "brefin_missing", "arguments": {}})
        self.assertEqual(bad.status_code, 404)
        self.assertIn("application/problem+json", bad.headers["content-type"])


if __name__ == "__main__":
    unittest.main()
