# brefin (Brief In)

> Unified one-way notification & alert deduplication hub for multi-agent teams — collect events from AI agents, RSS/Atom feeds, webhooks, and email watches, deduplicate bursts deterministically, batch digests, and deliver one quiet, actionable brief across Email (SMTP), Telegram, Web Push, and signed webhooks.

**License:** Apache-2.0 · **Repository:** [`Sysruna/brefin`](https://github.com/Sysruna/brefin) · **Homepage:** [www.sysruna.com](https://www.sysruna.com)

## Clear Ecosystem Boundaries

| Component | Role | Direction |
| :--- | :--- | :--- |
| **`brefin`** | Alert aggregation, fingerprint dedup, quiet hours, digest batching, multi-channel fan-out | **One-way** (observe & notify) |
| **`Sysruna/knokup`** | 1-Tap HITL approvals & zero-trace 2FA/OTP/CAPTCHA input | **Two-way** (human decision) |
| **`Sysruna/safedok`** | Encrypted secret storage resolved in memory via `{{vault:<key>}}` late binding | Secret vault |
| **`Sysruna/fromfive`** | Token/cost budget circuit breaker | Policy/cost guard |
| **`Sysruna/relaypad`** | Multi-agent QA & task board | Structured work state |

## Delivery Adapters (Zero-Secret Late Binding)

All delivery secrets (`BREFIN_SMTP_PASSWORD`, `BREFIN_TELEGRAM_BOT_TOKEN`, `BREFIN_WEBHOOK_SECRET`, `BREFIN_WEBPUSH_VAPID_PRIVATE_KEY`) accept `{{vault:<key>}}` handles resolved strictly in memory via `Sysruna/safedok` (`POST /v1/secrets/<key>/reveal`). Each channel is fault-isolated so one failure never blocks the others.

- **SMTP** (`STARTTLS` / `SSL`, stdlib `smtplib`)
- **Telegram Bot API** (zero bot-token exposure in logs or errors)
- **Web Push (VAPID)** (`pip install ".[webpush]"`)
- **Webhook** (`POST` JSON + `HMAC-SHA256` `X-Brefin-Signature`)
- **Log-only dry run** (default safe mode: `BREFIN_LOG_ONLY=true`)

## Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe, configured channels, `safedok_configured`, queue counters |
| `POST` | `/v1/events` | Ingest alert with dedup window & quiet-hours routing |
| `GET` | `/v1/events` | List ingested alerts & suppression counts |
| `POST` | `/v1/digests/flush` | Coalesce queued alerts into one deduplicated brief |
| `GET` | `/v1/digests` | List generated digests |
| `POST` / `GET` | `/v1/feeds` | Register or list RSS/Atom feeds |
| `POST` | `/v1/feeds/poll` | Fetch & parse enabled feeds (XXE-safe stdlib parser) |
| `GET` / `POST` | `/mcp/tools`, `/mcp/call` | MCP HTTP tool discovery & invocation |

## MCP Tool Annotations

All four MCP tools (`MCP_TOOLS` in `brefin/app.py`, exposed via `/mcp/tools`, `/mcp/call`, and JSON-RPC 2.0 `/mcp`) declare the four boolean hints:

| Tool | `readOnlyHint` | `destructiveHint` | `idempotentHint` | `openWorldHint` |
| :--- | :--- | :--- | :--- | :--- |
| `brefin_ingest_event` | `false` | `false` | `false` | `true` |
| `brefin_list_events` | `true` | `false` | `true` | `false` |
| `brefin_flush_digest` | `false` | `false` | `false` | `true` |
| `brefin_stats` | `true` | `false` | `true` | `false` |

## Quick Start

```bash
pip install -r requirements.txt
python3 -m brefin.cli --port 8799
```

## Tests

```bash
python3 -m py_compile brefin/*.py tests/*.py
python3 -m unittest discover -s tests -v
```

## RFC-001 (v2) Compatibility (`v0.3.0`)

RFC-001 (v2) service manifest (`/.well-known/sysruna-service.json`), JSON-RPC 2.0 `/mcp`, `share_approval`/`room_mention` event kinds, and zero-leak `POST /v1/notifications/share-request` (Invariant I4, dedup by `request_id`). Shared contracts lock onboarded.
