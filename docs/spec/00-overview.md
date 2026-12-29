# 00 · Overview

**Dead Stock Doctor** is a self-healing markdown-pricing system for perishable stock. Agents propose prices,
deterministic code decides, and every night the system learns lessons from its regret that improve the next day.

Architecture page: https://claude.ai/artifact/GTpnb1nXkwU4k4usTw5txJ

## What the two-day build is

A laptop demo of the self-healing loop, running in `docker compose`: a simulated store sells perishable
batches, a Watchdog flags at-risk batches, agents propose markdowns, guardrails auto-approve or send them to a
manager, and a nightly learning job turns regret into lessons and posteriors that change the next day's prices.
A 10-day experiment shows regret with learning on vs off.

## What it is not

Out of scope: AKS, API Management, Terraform, Azure Service Bus and monitoring stacks. Shoppers, cafés and the
clock are simulated; real POS, CRM and WhatsApp adapters exist behind flags but are off by default (D59). What
replaces each platform piece: D49.

## Services

| Service | Port | Owner | Role |
|---|---|---|---|
| simulator | 8004 | A | clock, shoppers, shelf labels, replay |
| inventory | 8002 | A | stock, batches, sales, proposals |
| context (profile `live`) | 8003 | A | real weather (Open-Meteo), local events, paydays per sim day (D62) |
| watchdog | – | A | at-risk checkpoints, day close (inventory image) |
| orchestrator | 8010 | B | builds AgentTasks, calls agents, applies guardrails |
| domain_mcp | 8101 | B | MCP tools for the orchestrator |
| outreach_mcp | 8104 | B | offers out, café replies in (MCP, D59) |
| pos_esl_mcp | 8105 | B | shelf labels (MCP, D59) |
| auth (stretch) | 8001 | B | Google sign-in, JWT |
| web | 5173 (dev) | B | manager dashboard |
| pricing_agent | 8201 | C | Thompson-sampling bandit, no LLM |
| bundle_agent | 8202 | C | meal-kit bundles (LLM) |
| loyalty_agent (stretch) | 8203 | C | targeted offers (LLM) |
| b2b_agent (stretch) | 8204 | C | café bulk deals (LLM) |
| memory | 8005 | C | lessons (pgvector), posteriors |
| learning | 8006 | C | nightly replay, critic, curator, curve |
| db / redis | 5432 / 6379 | A | pgvector Postgres 16, Redis 7 Streams |

Specs: [flows](01-flows.md) · [events](02-events.md) · [HTTP APIs](03-http-apis.md) ·
[algorithms](04-algorithms.md) · [rules](05-rules.md) · [decisions](06-decisions.md) · [JSON Schemas](schemas/)
