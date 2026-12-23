"""SQLite persistence layer for brefin events, dedup counters, feeds, and digests."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from typing import Any


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class BrefinStore:
    def __init__(self, db_path: str = ":memory:") -> None:
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    fingerprint TEXT NOT NULL,
                    source TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    body TEXT NOT NULL,
                    url TEXT NOT NULL,
                    tags_json TEXT NOT NULL,
                    escalate_to TEXT,
                    route TEXT NOT NULL,
                    suppressed_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    last_seen_at REAL NOT NULL,
                    digest_id TEXT
                );
                CREATE INDEX IF NOT EXISTS idx_events_fp_ts ON events(fingerprint, last_seen_at DESC);
                CREATE INDEX IF NOT EXISTS idx_events_digest ON events(route, digest_id);

                CREATE TABLE IF NOT EXISTS digests (
                    id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    event_count INTEGER NOT NULL,
                    suppressed_total INTEGER NOT NULL,
                    summary_json TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS feeds (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL UNIQUE,
                    source_name TEXT NOT NULL,
                    severity TEXT NOT NULL DEFAULT 'info',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    last_polled_at REAL,
                    created_at REAL NOT NULL
                );
                """
            )
            self._conn.commit()

    def find_active_event(self, fingerprint: str, now_ts: float, window_seconds: int) -> dict[str, Any] | None:
        cutoff = now_ts - window_seconds
        with self._lock:
            row = self._conn.execute(
                """
                SELECT * FROM events
                WHERE fingerprint = ? AND last_seen_at >= ? AND route != 'suppressed'
                ORDER BY last_seen_at DESC LIMIT 1
                """,
                (fingerprint, cutoff),
            ).fetchone()
        return self._row_to_event(row) if row else None

    def increment_suppressed(self, event_id: str, now_ts: float) -> dict[str, Any]:
        with self._lock:
            self._conn.execute(
                """
                UPDATE events
                SET suppressed_count = suppressed_count + 1, last_seen_at = ?
                WHERE id = ?
                """,
                (now_ts, event_id),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return self._row_to_event(row)

    def insert_event(
        self,
        *,
        fingerprint: str,
        source: str,
        kind: str,
        severity: str,
        title: str,
        body: str,
        url: str,
        tags: list[str],
        escalate_to: str | None,
        route: str,
        now_ts: float,
    ) -> dict[str, Any]:
        eid = uuid.uuid4().hex
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO events (
                    id, fingerprint, source, kind, severity, title, body, url,
                    tags_json, escalate_to, route, suppressed_count, created_at, last_seen_at, digest_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, NULL)
                """,
                (eid, fingerprint, source, kind, severity, title, body, url, json.dumps(tags), escalate_to, route, now_ts, now_ts),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM events WHERE id = ?", (eid,)).fetchone()
        return self._row_to_event(row)

    def list_events(self, limit: int = 50, source: str | None = None, severity: str | None = None) -> list[dict[str, Any]]:
        limit = max(1, min(200, limit))
        clauses = []
        params: list[Any] = []
        if source:
            clauses.append("source = ?")
            params.append(source)
        if severity:
            clauses.append("severity = ?")
            params.append(severity.lower())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._lock:
            rows = self._conn.execute(
                f"SELECT * FROM events {where} ORDER BY last_seen_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def flush_digest(self, now_ts: float) -> dict[str, Any] | None:
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT * FROM events
                WHERE route = 'queued_digest' AND digest_id IS NULL
                ORDER BY created_at ASC
                """
            ).fetchall()
            if not rows:
                return None
            events = [self._row_to_event(r) for r in rows]
            digest_id = uuid.uuid4().hex
            by_source: dict[str, list[dict[str, Any]]] = {}
            suppressed_total = 0
            for ev in events:
                suppressed_total += ev["suppressed_count"]
                by_source.setdefault(ev["source"], []).append(
                    {
                        "id": ev["id"],
                        "severity": ev["severity"],
                        "title": ev["title"],
                        "url": ev["url"],
                        "suppressed_count": ev["suppressed_count"],
                        "escalate_to": ev["escalate_to"],
                    }
                )
            summary = {
                "digest_id": digest_id,
                "created_at": _iso(datetime.fromtimestamp(now_ts, tz=timezone.utc)),
                "event_count": len(events),
                "suppressed_total": suppressed_total,
                "sources": by_source,
            }
            self._conn.execute(
                "INSERT INTO digests (id, created_at, event_count, suppressed_total, summary_json) VALUES (?, ?, ?, ?, ?)",
                (digest_id, now_ts, len(events), suppressed_total, json.dumps(summary, ensure_ascii=False)),
            )
            self._conn.executemany(
                "UPDATE events SET digest_id = ? WHERE id = ?",
                [(digest_id, ev["id"]) for ev in events],
            )
            self._conn.commit()
        return summary

    def list_digests(self, limit: int = 20) -> list[dict[str, Any]]:
        limit = max(1, min(100, limit))
        with self._lock:
            rows = self._conn.execute(
                "SELECT summary_json FROM digests ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [json.loads(r["summary_json"]) for r in rows]

    def add_feed(self, url: str, source_name: str, severity: str, now_ts: float) -> dict[str, Any]:
        fid = uuid.uuid4().hex
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO feeds (id, url, source_name, severity, enabled, last_polled_at, created_at)
                VALUES (?, ?, ?, ?, 1, NULL, ?)
                ON CONFLICT(url) DO UPDATE SET source_name=excluded.source_name, severity=excluded.severity, enabled=1
                """,
                (fid, url, source_name, severity.lower(), now_ts),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM feeds WHERE url = ?", (url,)).fetchone()
        return dict(row)

    def list_feeds(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute("SELECT * FROM feeds ORDER BY created_at DESC").fetchall()
        return [dict(r) for r in rows]

    def mark_feed_polled(self, feed_id: str, now_ts: float) -> None:
        with self._lock:
            self._conn.execute("UPDATE feeds SET last_polled_at = ? WHERE id = ?", (now_ts, feed_id))
            self._conn.commit()

    def stats(self) -> dict[str, int]:
        with self._lock:
            total = self._conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
            suppressed = self._conn.execute("SELECT COALESCE(SUM(suppressed_count), 0) FROM events").fetchone()[0]
            queued = self._conn.execute(
                "SELECT COUNT(*) FROM events WHERE route = 'queued_digest' AND digest_id IS NULL"
            ).fetchone()[0]
            feeds = self._conn.execute("SELECT COUNT(*) FROM feeds WHERE enabled = 1").fetchone()[0]
            digests = self._conn.execute("SELECT COUNT(*) FROM digests").fetchone()[0]
        return {
            "events_total": int(total),
            "suppressed_total": int(suppressed),
            "queued_for_digest": int(queued),
            "feeds_enabled": int(feeds),
            "digests_total": int(digests),
        }

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "fingerprint": row["fingerprint"],
            "source": row["source"],
            "kind": row["kind"],
            "severity": row["severity"],
            "title": row["title"],
            "body": row["body"],
            "url": row["url"],
            "tags": json.loads(row["tags_json"]),
            "escalate_to": row["escalate_to"],
            "route": row["route"],
            "suppressed_count": row["suppressed_count"],
            "created_at": _iso(datetime.fromtimestamp(row["created_at"], tz=timezone.utc)),
            "last_seen_at": _iso(datetime.fromtimestamp(row["last_seen_at"], tz=timezone.utc)),
            "digest_id": row["digest_id"],
        }
