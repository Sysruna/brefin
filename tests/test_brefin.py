from __future__ import annotations

import unittest
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from brefin.app import create_app
from brefin.config import Settings
from brefin.dedup import canonicalize_url, compute_fingerprint, is_quiet_hour, scrub_sensitive
from brefin.dispatcher import sign_payload
from brefin.feeds import parse_feed_xml
from zoneinfo import ZoneInfo


class FakeClock:
    def __init__(self, dt: datetime) -> None:
        self.dt = dt

    def __call__(self) -> datetime:
        return self.dt


class BrefinTestCase(unittest.TestCase):
    def test_canonical_url_and_fingerprint(self) -> None:
        u1 = canonicalize_url("https://Example.com/post/1/?utm_source=x&b=2&a=1")
        u2 = canonicalize_url("https://example.com/post/1?a=1&b=2&gclid=999")
        self.assertEqual(u1, u2)
        fp1 = compute_fingerprint("agent-a", "Disk usage high 12345", u1)
        fp2 = compute_fingerprint("agent-a", "disk  usage high 67890", u2)
        self.assertEqual(fp1, fp2)

    def test_secret_scrubbing(self) -> None:
        cleaned = scrub_sensitive("fail Bearer abcdef123 api_key=sk-test-999")
        self.assertNotIn("abcdef123", cleaned)
        self.assertNotIn("sk-test-999", cleaned)
        self.assertIn("[REDACTED]", cleaned)

    def test_quiet_hours_overnight(self) -> None:
        kst = ZoneInfo("Asia/Seoul")
        # 2026-12-23 15:00 UTC = 2026-12-24 00:00 KST (quiet)
        self.assertTrue(is_quiet_hour(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc), kst, 23, 7))
        # 2026-12-23 02:00 UTC = 2026-12-23 11:00 KST (active)
        self.assertFalse(is_quiet_hour(datetime(2026, 12, 23, 2, 0, tzinfo=timezone.utc), kst, 23, 7))

    def test_rss_and_atom_parsing_and_xxe_block(self) -> None:
        rss = """<?xml version="1.0"?>
        <rss version="2.0"><channel><item>
          <title>New Release</title>
          <link>https://example.com/r1</link>
          <description>v1.0 out</description>
          <guid>r1</guid>
        </item></channel></rss>"""
        entries = parse_feed_xml(rss)
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].dedup_key, "r1")

        atom = """<?xml version="1.0"?>
        <feed xmlns="http://www.w3.org/2005/Atom"><entry>
          <id>tag:a1</id><title>Atom Entry</title>
          <link href="https://example.com/a1"/><summary>hello</summary>
        </entry></feed>"""
        entries2 = parse_feed_xml(atom)
        self.assertEqual(len(entries2), 1)
        self.assertEqual(entries2[0].url, "https://example.com/a1")

        xxe = '<?xml version="1.0"?><!DOCTYPE foo [<!ENTITY xxe "bad">]><rss/>'
        with self.assertRaises(ValueError):
            parse_feed_xml(xxe)

    def test_dedup_window_and_digest_flush(self) -> None:
        # 00:00 KST (quiet hour enabled)
        clk = FakeClock(datetime(2026, 12, 23, 15, 0, tzinfo=timezone.utc))
        cfg = Settings(quiet_hours_enabled=True, quiet_start_hour=23, quiet_end_hour=7, dedup_window_seconds=600)
        client = TestClient(create_app(settings=cfg, clock=clk))

        self.assertTrue(client.get("/health").json()["ok"])

        # First warn during quiet hours -> queued_digest
        r1 = client.post("/v1/events", json={"source": "runa", "severity": "warn", "title": "CPU Spike", "url": "https://x.test/1?utm_source=a"})
        self.assertEqual(r1.status_code, 202)
        self.assertEqual(r1.json()["route"], "queued_digest")

        # Duplicate within window -> suppressed
        clk.dt = datetime(2026, 12, 23, 15, 5, tzinfo=timezone.utc)
        r2 = client.post("/v1/events", json={"source": "runa", "severity": "warn", "title": "CPU Spike", "url": "https://x.test/1"})
        self.assertEqual(r2.json()["status"], "deduplicated")
        self.assertEqual(r2.json()["event"]["suppressed_count"], 1)

        # Critical bypasses quiet hours -> deliver_now
        r3 = client.post("/v1/events", json={"source": "ereon", "severity": "critical", "title": "Service Down", "escalate_to": "knokup"})
        self.assertEqual(r3.json()["route"], "deliver_now")
        self.assertTrue(r3.json()["dispatched"])

        # Flush digest coalesces queued warn + suppressed count
        fd = client.post("/v1/digests/flush").json()
        self.assertTrue(fd["flushed"])
        self.assertEqual(fd["digest"]["event_count"], 1)
        self.assertEqual(fd["digest"]["suppressed_total"], 1)

        # Second flush is empty
        self.assertFalse(client.post("/v1/digests/flush").json()["flushed"])

        # Feed poll ingests & deduplicates on second poll
        rss_xml = """<rss version="2.0"><channel><item><title>AI News</title><link>https://news.test/1</link><guid>n1</guid></item></channel></rss>"""
        c2 = TestClient(create_app(settings=cfg, clock=clk, feed_fetcher=lambda _u: rss_xml))
        self.assertEqual(c2.post("/v1/feeds", json={"url": "https://news.test/rss", "source_name": "news"}).status_code, 201)
        self.assertEqual(c2.post("/v1/feeds/poll").json()["ingested"], 1)
        self.assertEqual(c2.post("/v1/feeds/poll").json()["deduplicated"], 1)

    def test_auth_rfc9457_and_mcp(self) -> None:
        cfg = Settings(api_token="unit-test-token")
        client = TestClient(create_app(settings=cfg))

        # Unauth returns RFC 9457 problem+json
        r = client.get("/v1/events")
        self.assertEqual(r.status_code, 401)
        self.assertIn("application/problem+json", r.headers["content-type"])

        h = {"Authorization": "Bearer unit-test-token"}
        tools = client.get("/mcp/tools", headers=h).json()["tools"]
        self.assertEqual(len(tools), 4)

        res = client.post("/mcp/call", headers=h, json={"name": "brefin_stats", "arguments": {}})
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["result"]["events_total"], 0)

        bad = client.post("/mcp/call", headers=h, json={"name": "nonexistent"})
        self.assertEqual(bad.status_code, 404)
        self.assertIn("application/problem+json", bad.headers["content-type"])

    def test_hmac_webhook_signature(self) -> None:
        sig = sign_payload("top-secret", b'{"ok":true}')
        self.assertTrue(sig.startswith("sha256="))
        self.assertEqual(len(sig), 7 + 64)


if __name__ == "__main__":
    unittest.main()
