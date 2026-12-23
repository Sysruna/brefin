# Changelog

## [0.1.0] - 2026-12-23

### Added
- FastAPI HTTP + MCP server (`brefin/app.py`, `brefin/cli.py`) with `/health`, `/ready`, `/v1/events`, `/v1/digests`, `/v1/feeds`, `/mcp/tools`, and `/mcp/call`
- Deterministic SHA-256 fingerprint deduplication engine (`brefin/dedup.py`) with URL canonicalization, numeric-run collapsing, and sensitive-value scrubbing
- Overnight-aware quiet-hours routing (`critical` bypass, `info`/`quiet` digest queueing)
- Digest batching & suppression-count rollups (`POST /v1/digests/flush`)
- Safe stdlib RSS/Atom XML parser rejecting `DOCTYPE`/`ENTITY` (XXE protection)
- HMAC-SHA256 signed webhook dispatcher with safe log-only dry-run default
- RFC 9457 `application/problem+json` error responses and constant-time Bearer token auth
- `manifest/sysruna-service.json`, `Dockerfile`, `docker-compose.example.yml`, `.env.example`, CI & DCO workflows, and unit tests
