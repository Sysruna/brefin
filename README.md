# brefin (Brief In)

> One-way notification & alert aggregation hub for multi-agent teams — collect events from AI agents, RSS feeds, webhooks, and email watches, deduplicate them cleanly, batch digests, and deliver one quiet, actionable brief.

**Status:** Private staging inside `Sysruna-Labs` (preparing for `Sysruna/brefin` open-source release under `Apache-2.0`).

## Why `brefin`?

As the number of autonomous agents, monitors, and feeds grows, users get flooded by duplicate alerts and noisy emails. `brefin` absorbs every one-way signal and turns it into deduplicated, prioritized briefs.

## Clear Ecosystem Boundaries

| Component | Role | Direction |
| :--- | :--- | :--- |
| **`brefin`** | RSS / webhook / email / multi-agent alert aggregation, fingerprint dedup, quiet hours, digest batching | **One-way** (observe & notify) |
| **`Sysruna/knokup`** | 1-Tap HITL approvals & ephemeral 2FA/OTP/CAPTCHA input (TTL fail-closed, zero-trace) | **Two-way** (human decision) |
| **`Sysruna/fromfive`** | Token/cost budget circuit breaker | Policy/cost guard |
| **`Sysruna/relaypad`** | Multi-agent QA & task board | Structured work state |

## Planned Core Features

1. **Multi-source ingest** — RSS/Atom, HTTP webhooks, scheduled HTTP change feeds, and email/agent event push (`POST /v1/events`)
2. **Deterministic deduplication** — fingerprint/hash windowing (`source + key + normalized title`) + suppression counters
3. **Priority & quiet hours** — severity tiers (`info`, `warn`, `critical`), critical bypass, KST/timezone quiet windows
4. **Digest batching** — coalesce low-priority alerts into hourly/daily briefs
5. **Pluggable delivery adapters** — Email, Telegram, Discord, Web Push, EreOn notification card
6. **Agent-native contracts** — `GET /health`, `GET /ready`, RFC 9457 errors, MCP tools, `service-manifest.json`

## Planned Integration (No Re-implementation)

- Identity/session verification: `Sysruna/ufq-id`
- Persistent secrets (SMTP/bot tokens): `Sysruna/safedok`
- Approval escalation (when an alert needs human approval): hand off to `Sysruna/knokup`
