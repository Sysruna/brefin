# brefin (Brief In)

> Unified one-way notification & alert deduplication hub for multi-agent teams — collect events from AI agents, RSS/Atom feeds, webhooks, and email watches, deduplicate bursts deterministically, batch digests, and deliver one quiet, actionable brief.

**Status:** Private staging inside `Sysruna-Labs` (preparing for `Sysruna/brefin` open-source release under `Apache-2.0`).

## Clear Ecosystem Boundaries

| Component | Role | Direction |
| :--- | :--- | :--- |
| **`brefin`** | Alert aggregation, fingerprint dedup, quiet hours, digest batching, outbound fan-out | **One-way** (observe & notify) |
| **`Sysruna/knokup`** | 1-Tap HITL approvals & zero-trace 2FA/OTP/CAPTCHA input | **Two-way** (human decision) |
| **`Sysruna/fromfive`** | Token/cost budget circuit breaker | Policy/cost guard |
| **`Sysruna/relaypad`** | Multi-agent QA & task board | Structured work state |

## Endpoints

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `GET` | `/health` | Liveness probe |
| `GET` | `/ready` | Readiness probe + queue counters |
| `POST` | `/v1/events` | Ingest alert with dedup window & quiet-hours routing |
| `GET` | `/v1/events` | List ingested alerts & suppression counts |
| `POST` | `/v1/digests/flush` | Coalesce queued alerts into one deduplicated brief |
| `GET` | `/v1/digests` | List generated digests |
| `POST` / `GET` | `/v1/feeds` | Register or list RSS/Atom feeds |
| `POST` | `/v1/feeds/poll` | Fetch & parse enabled feeds (XXE-safe stdlib parser) |
| `GET` / `POST` | `/mcp/tools`, `/mcp/call` | MCP HTTP tool discovery & invocation |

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
