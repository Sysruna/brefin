"""FastAPI HTTP & MCP server for brefin (Brief In)."""

from __future__ import annotations

import hmac
from datetime import datetime
from typing import Any, Callable, Literal

from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import __version__
from .config import Settings, load_settings
from .dedup import canonicalize_url, compute_fingerprint, decide_route, scrub_sensitive
from .dispatcher import Dispatcher
from .feeds import fetch_feed_xml, parse_feed_xml
from .store import BrefinStore, utc_now

PROBLEM_BASE = "https://www.sysruna.com/problems/brefin"


class ProblemError(Exception):
    def __init__(self, status: int, title: str, detail: str, code: str = "error") -> None:
        super().__init__(detail)
        self.status = status
        self.title = title
        self.detail = detail
        self.code = code


class EventIn(BaseModel):
    source: str = Field(..., min_length=1, max_length=120)
    kind: Literal["agent", "rss", "webhook", "email", "monitor", "share_approval", "room_mention"] = "agent"
    severity: Literal["info", "warn", "critical"] = "warn"
    title: str = Field(..., min_length=1, max_length=300)
    body: str = Field(default="", max_length=4000)
    url: str = Field(default="", max_length=1000)
    dedup_key: str | None = Field(default=None, max_length=300)
    tags: list[str] = Field(default_factory=list, max_length=20)
    escalate_to: Literal["knokup"] | None = None


class FeedIn(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)
    source_name: str = Field(..., min_length=1, max_length=120)
    severity: Literal["info", "warn", "critical"] = "info"


class ShareRequestNoticeIn(BaseModel):
    request_id: str = Field(..., min_length=4, max_length=120)
    owner_id: str = Field(..., min_length=1, max_length=120)
    target_room_id: str = Field(..., min_length=1, max_length=120)
    target_room_title: str = Field(default="Room", max_length=120)
    kind: Literal["share_approval", "room_mention"] = "share_approval"
    urgent: bool = True
    expires_at: str | None = Field(default=None, max_length=64)


class McpCallIn(BaseModel):
    name: str
    arguments: dict[str, Any] = Field(default_factory=dict)


MCP_TOOLS = [
    {
        "name": "brefin_ingest_event",
        "description": "Submit a one-way alert or observation with deterministic deduplication and quiet-hours routing.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "inputSchema": EventIn.model_json_schema(),
    },
    {
        "name": "brefin_list_events",
        "description": "List recent ingested alerts with their suppression counts and routing state.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
                "source": {"type": "string"},
                "severity": {"type": "string", "enum": ["info", "warn", "critical"]},
            },
        },
    },
    {
        "name": "brefin_flush_digest",
        "description": "Coalesce queued low-priority/quiet-hour alerts into one deduplicated brief.",
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "idempotentHint": False, "openWorldHint": True},
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "brefin_stats",
        "description": "Return notification aggregation and suppression counters.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _problem_response(status: int, title: str, detail: str, code: str, instance: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        media_type="application/problem+json",
        content={
            "type": f"{PROBLEM_BASE}/{code}",
            "title": title,
            "status": status,
            "detail": detail,
            "instance": instance,
        },
    )


def create_app(
    settings: Settings | None = None,
    clock: Callable[[], datetime] = utc_now,
    feed_fetcher: Callable[[str], str] = fetch_feed_xml,
) -> FastAPI:
    cfg = settings or load_settings()
    store = BrefinStore(cfg.db_path)
    dispatcher = Dispatcher(cfg)

    app = FastAPI(
        title="brefin (Brief In)",
        version=__version__,
        description="Unified one-way notification & alert deduplication hub for AI agents, RSS, webhooks & email.",
    )
    app.state.settings = cfg
    app.state.store = store
    app.state.dispatcher = dispatcher

    @app.exception_handler(ProblemError)
    async def handle_problem(request: Request, exc: ProblemError) -> JSONResponse:
        return _problem_response(exc.status, exc.title, exc.detail, exc.code, str(request.url.path))

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _problem_response(422, "Validation Error", "Request payload failed schema validation.", "validation-error", str(request.url.path))

    def require_auth(authorization: str | None = Header(default=None)) -> None:
        if not cfg.api_token:
            return
        expected = f"Bearer {cfg.api_token}"
        if not authorization or not hmac.compare_digest(authorization, expected):
            raise ProblemError(401, "Unauthorized", "Valid Bearer token required.", "unauthorized")

    def ingest_event(payload: EventIn) -> dict[str, Any]:
        now_dt = clock()
        now_ts = now_dt.timestamp()
        clean_title = scrub_sensitive(payload.title)
        clean_body = scrub_sensitive(payload.body)
        canon_url = canonicalize_url(payload.url)
        fp = compute_fingerprint(payload.source, clean_title, canon_url, payload.dedup_key)

        existing = store.find_active_event(fp, now_ts, cfg.dedup_window_seconds)
        if existing is not None:
            updated = store.increment_suppressed(existing["id"], now_ts)
            return {
                "status": "deduplicated",
                "route": "suppressed",
                "dispatched": False,
                "event": updated,
            }

        route = decide_route(
            severity=payload.severity,
            is_duplicate=False,
            quiet_enabled=cfg.quiet_hours_enabled,
            now_utc=now_dt,
            tz=cfg.tz,
            quiet_start=cfg.quiet_start_hour,
            quiet_end=cfg.quiet_end_hour,
        )
        event = store.insert_event(
            fingerprint=fp,
            source=payload.source.strip(),
            kind=payload.kind,
            severity=payload.severity,
            title=clean_title,
            body=clean_body,
            url=canon_url,
            tags=[t.strip() for t in payload.tags if t.strip()][:20],
            escalate_to=payload.escalate_to,
            route=route,
            now_ts=now_ts,
        )
        dispatch_result = None
        if route == "deliver_now":
            dispatch_result = dispatcher.send("alert", event)
        return {
            "status": "accepted",
            "route": route,
            "dispatched": bool(dispatch_result and dispatch_result.get("delivered")),
            "dispatch": dispatch_result,
            "event": event,
        }

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"ok": True, "service": "brefin", "version": __version__}

    @app.get("/ready")
    def ready() -> dict[str, Any]:
        return {
            "ready": True,
            "service": "brefin",
            "version": __version__,
            "channels": dispatcher.configured_channels(),
            "safedok_configured": bool(cfg.safedok_url),
            "stats": store.stats(),
        }

    @app.get("/v1/stats", dependencies=[Depends(require_auth)])
    def stats() -> dict[str, Any]:
        return store.stats()

    @app.post("/v1/events", status_code=202, dependencies=[Depends(require_auth)])
    def post_event(payload: EventIn) -> dict[str, Any]:
        return ingest_event(payload)

    @app.get("/v1/events", dependencies=[Depends(require_auth)])
    def get_events(
        limit: int = Query(default=50, ge=1, le=200),
        source: str | None = Query(default=None),
        severity: str | None = Query(default=None),
    ) -> dict[str, Any]:
        items = store.list_events(limit=limit, source=source, severity=severity)
        return {"count": len(items), "events": items}

    @app.post("/v1/digests/flush", dependencies=[Depends(require_auth)])
    def flush_digest() -> dict[str, Any]:
        summary = store.flush_digest(clock().timestamp())
        if summary is None:
            return {"flushed": False, "digest": None}
        dispatch_result = dispatcher.send("digest", summary)
        return {"flushed": True, "dispatch": dispatch_result, "digest": summary}

    @app.get("/v1/digests", dependencies=[Depends(require_auth)])
    def get_digests(limit: int = Query(default=20, ge=1, le=100)) -> dict[str, Any]:
        digests = store.list_digests(limit=limit)
        return {"count": len(digests), "digests": digests}

    @app.post("/v1/feeds", status_code=201, dependencies=[Depends(require_auth)])
    def create_feed(payload: FeedIn) -> dict[str, Any]:
        if not payload.url.startswith(("https://", "http://")):
            raise ProblemError(400, "Invalid Feed URL", "Feed URL must use http:// or https://.", "invalid-feed-url")
        feed = store.add_feed(payload.url.strip(), payload.source_name.strip(), payload.severity, clock().timestamp())
        return {"feed": feed}

    @app.get("/v1/feeds", dependencies=[Depends(require_auth)])
    def list_feeds() -> dict[str, Any]:
        feeds = store.list_feeds()
        return {"count": len(feeds), "feeds": feeds}

    @app.post("/v1/feeds/poll", dependencies=[Depends(require_auth)])
    def poll_feeds() -> dict[str, Any]:
        now_ts = clock().timestamp()
        ingested = 0
        deduplicated = 0
        errors: list[dict[str, str]] = []
        for feed in store.list_feeds():
            if not feed["enabled"]:
                continue
            try:
                xml_text = feed_fetcher(feed["url"])
                entries = parse_feed_xml(xml_text)
                for entry in entries:
                    res = ingest_event(
                        EventIn(
                            source=feed["source_name"],
                            kind="rss",
                            severity=feed["severity"],
                            title=entry.title,
                            body=entry.summary,
                            url=entry.url,
                            dedup_key=entry.dedup_key,
                        )
                    )
                    if res["status"] == "deduplicated":
                        deduplicated += 1
                    else:
                        ingested += 1
                store.mark_feed_polled(feed["id"], now_ts)
            except Exception as exc:
                errors.append({"feed": feed["source_name"], "error": scrub_sensitive(str(exc))[:200]})
        return {"ingested": ingested, "deduplicated": deduplicated, "errors": errors}

    @app.get("/.well-known/sysruna-service.json")
    def service_manifest() -> dict[str, Any]:
        return {
            "name": "brefin",
            "service_urn": f"urn:x-sysruna:adapter:sysruna/brefin@{__version__}",
            "version": __version__,
            "contracts_version": "0.2.2",
            "mcp_protocol_version": "2026-07-28",
            "status": "public",
            "layer": "notifications",
            "repository": "https://github.com/Sysruna/brefin",
            "license": "Apache-2.0",
            "summary": "One-way event ingestion, SHA-256 dedup, quiet-hours routing, and zero-leak RFC-001 share-approval alerts.",
            "interfaces": ["http", "mcp"],
            "healthPath": "/health",
            "mcpEndpoint": "/mcp",
            "authModes": ["bearer", "ufq-id"],
        }

    @app.post("/v1/notifications/share-request", dependencies=[Depends(require_auth)])
    def share_request_notice(payload: ShareRequestNoticeIn) -> dict[str, Any]:
        # Invariant I4: Strictly allowlisted zero-leak fields only (no source_room, mem_ids, or payload).
        safe_title = (
            f"Approval requested for {payload.target_room_title}"
            if payload.kind == "share_approval"
            else f"Mention in {payload.target_room_title}"
        )
        safe_body = f"Action pending (ref: {payload.request_id}). Open EreOn to review."
        sev = "critical" if payload.urgent else "warn"
        ev = EventIn(
            source="knokup" if payload.kind == "share_approval" else "syncdok",
            kind=payload.kind,
            severity=sev,
            title=safe_title,
            body=safe_body,
            dedup_key=f"rfc001:{payload.kind}:{payload.request_id}",
            tags=["rfc-001", payload.kind, "zero-leak"],
            escalate_to="knokup" if payload.kind == "share_approval" else None,
        )
        res = ingest_event(ev)
        return {
            "ok": True,
            "zero_leak": True,
            "request_id": payload.request_id,
            "status": res["status"],
            "route": res.get("route", "immediate" if payload.urgent else res.get("route")),
        }

    @app.post("/mcp")
    async def mcp_jsonrpc(request: Request) -> dict[str, Any]:
        body = await request.json()
        mid = body.get("id")
        method = str(body.get("method") or "")
        params = body.get("params") or {}
        if method == "server/discover":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": "2026-07-28",
                    "stateless": True,
                    "contractsVersion": "0.2.2",
                    "serverInfo": {"name": "brefin", "version": __version__},
                    "capabilities": {"tools": {"listChanged": False}, "statelessDiscovery": True},
                    "tools": MCP_TOOLS,
                },
            }
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": "2026-07-28",
                    "serverInfo": {"name": "brefin", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": MCP_TOOLS}}
        if method == "tools/call":
            res = mcp_call(McpCallIn(name=str(params.get("name") or ""), arguments=dict(params.get("arguments") or {})))
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": str(res["result"])}], "isError": False}}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}

    @app.get("/mcp/tools", dependencies=[Depends(require_auth)])
    def mcp_tools() -> dict[str, Any]:
        return {"tools": MCP_TOOLS}

    @app.post("/mcp/call", dependencies=[Depends(require_auth)])
    def mcp_call(body: McpCallIn) -> dict[str, Any]:
        if body.name == "brefin_ingest_event":
            return {"result": ingest_event(EventIn(**body.arguments))}
        if body.name == "brefin_list_events":
            items = store.list_events(
                limit=int(body.arguments.get("limit", 50)),
                source=body.arguments.get("source"),
                severity=body.arguments.get("severity"),
            )
            return {"result": {"count": len(items), "events": items}}
        if body.name == "brefin_flush_digest":
            summary = store.flush_digest(clock().timestamp())
            return {"result": {"flushed": summary is not None, "digest": summary}}
        if body.name == "brefin_stats":
            return {"result": store.stats()}
        raise ProblemError(404, "Unknown MCP Tool", f"Tool '{body.name}' is not registered.", "unknown-mcp-tool")

    return app


app = create_app()
