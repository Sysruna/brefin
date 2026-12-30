<p align="center">
  <img src="./assets/banner.svg" alt="brefin — Unified One-Way Alert & Dedup Hub" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Sysruna/brefin/actions/workflows/ci.yml"><img src="https://github.com/Sysruna/brefin/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Sysruna/brefin/releases/tag/v0.3.0"><img src="https://img.shields.io/badge/Release-v0.3.0-6366f1?style=flat-square" alt="Release v0.3.0" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-3b82f6?style=flat-square" alt="Apache-2.0" /></a>
  <a href="./llms.txt"><img src="https://img.shields.io/badge/AI%20Index-llms.txt-22d3ee?style=flat-square" alt="llms.txt" /></a>
  <a href="https://www.sysruna.com/oss/brefin"><img src="https://img.shields.io/badge/Portal-sysruna.com%2Foss%2Fbrefin-0ea5e9?style=flat-square" alt="Portal" /></a>
</p>

# brefin (Brief In)

[Korean (`README.ko.md`)](./README.ko.md) · [Agent Spec (`llms.txt`)](./llms.txt) · [Full Context (`llms-full.txt`)](./llms-full.txt) · [Showcase](https://www.sysruna.com/oss/brefin)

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

---

<!-- sysruna-ecosystem-v022 -->
## Sysruna Agent-Native Control Plane (31 Modular Repositories)

Every module in the **[Sysruna](https://github.com/Sysruna)** ecosystem is **100% standalone**, vendor-neutral, licensed under **Apache-2.0**, and shares **byte-pinned `v0.2.2` Draft 2020-12 JSON Schema contracts**, **RFC 9457 Problem Details**, and **stateless MCP `2026-07-28`**. Compose any subset independently or orchestrate **29 registered downstream services** behind [`Sysruna/ereon`](https://github.com/Sysruna/ereon) (`factscan` incubates Stage-1 inside `siftdex`).

- **Identity & Secrets**: [`ufq-id`](https://github.com/Sysruna/ufq-id) · [`safedok`](https://github.com/Sysruna/safedok) · [`sigpass`](https://github.com/Sysruna/sigpass)
- **Governance, Evaluation, Grants & Discovery**: [`rolemd`](https://github.com/Sysruna/rolemd) · [`vestmd`](https://github.com/Sysruna/vestmd) · [`agentapis`](https://github.com/Sysruna/agentapis) · [`toolskim`](https://github.com/Sysruna/toolskim) · [`gorigate`](https://github.com/Sysruna/gorigate) · [`spanproof`](https://github.com/Sysruna/spanproof) · [`seednow`](https://github.com/Sysruna/seednow) · [`factscan`](https://github.com/Sysruna/factscan)
- **Memory, Kinship & Routing**: [`memseal`](https://github.com/Sysruna/memseal) · [`wayve`](https://github.com/Sysruna/wayve) · [`fromfive`](https://github.com/Sysruna/fromfive) · [`folkdex`](https://github.com/Sysruna/folkdex)
- **Execution, Browser, Voice, KVM, Spatial & Alerts**: [`kaged`](https://github.com/Sysruna/kaged) · [`leowser`](https://github.com/Sysruna/leowser) · [`clearsip`](https://github.com/Sysruna/clearsip) · [`knokup`](https://github.com/Sysruna/knokup) · [`brefin`](https://github.com/Sysruna/brefin) · [`cellvane`](https://github.com/Sysruna/cellvane) · [`siftdex`](https://github.com/Sysruna/siftdex) · [`keyhelm`](https://github.com/Sysruna/keyhelm) · [`tiltmo`](https://github.com/Sysruna/tiltmo)
- **Orchestration, Stage, Intents, Intake & Settlement**: [`ereon`](https://github.com/Sysruna/ereon) · [`syncdok`](https://github.com/Sysruna/syncdok) · [`relaypad`](https://github.com/Sysruna/relaypad) · [`vroker`](https://github.com/Sysruna/vroker) · [`mimeroom`](https://github.com/Sysruna/mimeroom) · [`podtap`](https://github.com/Sysruna/podtap) · [`askbay`](https://github.com/Sysruna/askbay)

Indexes: [Portal (`www.sysruna.com/oss`)](https://www.sysruna.com/oss) · [Org Profile](https://github.com/Sysruna) · [OSS Benchmarks](https://github.com/Sysruna/.github/blob/main/docs/OSS_BENCHMARKS.md) · [`llms.txt`](https://www.sysruna.com/llms.txt) · [`llms-full.txt`](https://www.sysruna.com/llms-full.txt)
<!-- /sysruna-ecosystem-v022 -->
