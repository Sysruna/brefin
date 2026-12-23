# Changelog

## [0.2.2] - 2026-12-23

### Added
- `Sysruna/safedok` zero-secret late binding (`brefin/vault.py`) matching `wayve`'s `POST /v1/secrets/<key>/reveal` contract for `{{vault:<key>}}` handles
- Multi-channel outbound adapters (`brefin/dispatcher.py`): **SMTP** (`STARTTLS`/`SSL`), **Telegram Bot API** (zero token leak on errors), **Web Push (VAPID)** (`pywebpush` optional extra), and **HMAC-SHA256 Webhook**
- Per-channel fault isolation during fan-out (one failing channel never blocks others)
- Channel readiness & `safedok_configured` metadata on `GET /ready`
- Public graduation release aligned with `Sysruna` `v0.2.2` contracts

## [0.1.0] - 2026-12-23

### Added
- FastAPI HTTP + MCP server (`brefin/app.py`, `brefin/cli.py`) with `/health`, `/ready`, `/v1/events`, `/v1/digests`, `/v1/feeds`, `/mcp/tools`, and `/mcp/call`
- Deterministic SHA-256 fingerprint deduplication engine (`brefin/dedup.py`) with URL canonicalization, numeric-run collapsing, and sensitive-value scrubbing
- Overnight-aware quiet-hours routing (`critical` bypass, `info`/`quiet` digest queueing)
- Digest batching & suppression-count rollups (`POST /v1/digests/flush`)
- Safe stdlib RSS/Atom XML parser rejecting `DOCTYPE`/`ENTITY` (XXE protection)
- RFC 9457 `application/problem+json` error responses and constant-time Bearer token auth
