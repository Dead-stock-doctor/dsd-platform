# Dead Stock Doctor

A self-healing markdown-pricing system for perishable stock. A simulated store sells batches that are about to
expire; a Watchdog flags at-risk batches; agents (a Thompson-sampling bandit and LLM agents for bundles, loyalty
offers and café deals) **propose** prices; deterministic guardrails **decide**, auto-approving small cuts and
sending the rest to a manager. Every night the learning service replays each batch at every discount, measures
regret, turns the worst cases into lessons and updates the bandit's posteriors — so the next day prices better.

**Architecture:** https://claude.ai/artifact/GTpnb1nXkwU4k4usTw5txJ

## Team and ownership

| Person | Role | Owns |
|---|---|---|
| A | Data and store | `libs/dsd_common/`, `services/simulator/`, `services/inventory/` (+ Watchdog), `docker-compose.yml`, `infra/`, `scripts/seed.py`, `scripts/run_day.py` |
| B | Orchestration and web | `contracts/`, `services/orchestrator/`, `services/domain_mcp/`, `services/pos_esl_mcp/`, `services/outreach_mcp/`, `services/auth/`, `services/storefront/`, `web/` |
| C | AI and learning | `services/pricing_agent/`, `services/bundle_agent/`, `services/memory/`, `services/learning/`, `services/loyalty_agent/`, `services/b2b_agent/`, `scripts/experiment.py` |

Shared by agreement: `docs/spec/`, `README.md`, `.env.example`, `CLAUDE.md`, `.github/`. Details and reviewers:
[`docs/ownership.md`](docs/ownership.md).

## What is built

Everything runs on one machine with `docker compose`; shoppers, cafés and the clock are simulated (`SIM_SEED`).

| Service | Port | What it does |
|---|---|---|
| `simulator` (A) | 8004 | Simulated clock and shoppers (demand from FreshRetailNet-50K, D47), shelf labels, loyalty members and partner cafés (`GET /loyalty/segments`, `GET /partners`), and `POST /replay`: the same day again at any discount |
| `inventory` (A) | 8002 | Stock, batches, sales (never oversells), proposals and manager approvals; events through an outbox |
| `watchdog` (A) | – | Wakes after every simulated hour, flags at-risk batches (`checkpoint.due`), closes the day (`outcome.recorded`, `day.closed`) |
| `orchestrator` (B) | 8010 | On `checkpoint.due` builds an `AgentTask`, asks the agents (LangGraph), applies the guardrails: small cuts go through on their own, the rest wait for a manager |
| `domain_mcp` (B) | 8101 | MCP tools the orchestrator reads with: at-risk batches, stock, day context, lessons, posteriors |
| `pos_esl_mcp` (B) | 8105 | MCP tools that put approved prices and kits on the shelf labels (simulator by default, a real POS/ESL webhook behind a flag), D59 |
| `outreach_mcp` (B) | 8104 | MCP tools that send approved offers (push/CRM) and café deals (WhatsApp) with code-written text, and take café replies through Prompt Shields, D59 |
| `auth` (B) | 8001 | Email/password accounts and Google sign-in; off (everyone is a demo manager) until configured, see `services/auth/README.md` |
| `web` (B) | 5173 | Manager dashboard: Today's prices (approve or override), Offers and deals, Lessons (pin, retire), Learning curve |
| `storefront` (B) | 8011 | Customer shop and business portal: web orders become real sales (`POST /sales`), restocks are new batches, a KYC agent advises and a manager decides, and code sets every negotiated price (D53–D57) |
| `pricing_agent` (C) | 8201 | Thompson-sampling bandit over discount arms, no LLM |
| `bundle_agent` (C) | 8202 | Meal-kit bundles with in-stock items (Azure OpenAI, with a rule-based fallback) |
| `loyalty_agent` (C, stretch) | 8203 | Private offers to a loyalty segment |
| `b2b_agent` (C, stretch) | 8204 | Bulk deals with partner cafés; negotiates over café replies (Prompt Shields when configured) |
| `memory` (C) | 8005 | Lessons in pgvector (candidate, active, pinned, retired) and the bandit's posteriors |
| `learning` (C) | 8006 | Nightly job: replays each batch at every discount, measures regret, the critic writes lessons, the curator confirms or retires them (probation, D42), posteriors are updated; `GET /curve` |
| `db`, `redis` (A) | 5432, 6379 | pgvector Postgres 16 (a schema per service); Redis 7 Streams as the event bus |

**The loop:** the Watchdog flags a batch → the orchestrator asks the agents → agents **propose** (citing lessons)
→ guardrails in code **decide** (floor, below-cost window, auto limits) → inventory records it and the shelf label
changes, or a manager approves it on *Today's prices* → shoppers buy → at night learning replays the day, writes
lessons from the worst regret and updates the posteriors → the next day's proposals use them. A lesson reaches agents
on day 3 at the earliest on its own (written night 1, confirmed night 2), or at once when a manager pins it (D50).

Out of scope, and what replaces each: Terraform, AKS, ACR / Argo CD, Azure Service Bus, API Management (D49).
Secrets come from `.env`, or from Azure Key Vault when `AZURE_KEYVAULT_URL` is set (D52).

## Repo map

```
contracts/          dsd-contracts: shared models (sim clock, events, a2a, api) + JSON Schema export   (B)
libs/dsd_common/    dsd-common: Redis Streams bus, sim clock, db, logging, Key Vault secrets          (A)
services/           one FastAPI service per folder (table above; ports in docs/spec/00-overview.md)
web/                React + Vite + TypeScript manager dashboard                                      (B)
scripts/            seed.py, run_day.py (A) · experiment.py (C)
infra/              Postgres init (pgvector, one schema per service)                                 (A)
docs/spec/          the source of truth: overview, flows, events, APIs, algorithms, rules, decisions, schemas
docs/plans/         the original per-person plans (PDF)
```

## Quick start

Needs Docker, [uv](https://docs.astral.sh/uv/) and `make` (on Windows without `make`, run the commands the
Makefile shows).

```bash
cp .env.example .env          # fill in secrets; change DB_HOST_PORT / REDIS_HOST_PORT if taken
uv sync --all-packages        # the scripts and tests run from this environment
make up                       # docker compose up -d --build
curl localhost:8004/health    # simulator; also 8002, 8010, 8101, 8201, 8202, 8005, 8006
make down
```

Without Azure OpenAI settings the agents and the critic fall back to rules, so the stack still runs end to end.

### Compose profiles

| Profile | Command | Adds |
|---|---|---|
| default | `docker compose up -d --build` | db, redis, simulator, inventory, watchdog, orchestrator, domain_mcp, auth, web, storefront, pricing_agent, bundle_agent, memory, learning |
| `stretch` | `docker compose --profile stretch up -d --build` | loyalty_agent and b2b_agent (offers and café deals) |
| `live` | `docker compose --profile live up -d --build` | context (:8003): real weather, local events and paydays; set `CONTEXT_SOURCE=live` for domain_mcp to read it (D62) |
| `observability` | `docker compose --profile observability up -d` | Prometheus (:9090), Loki, Alloy and Grafana (:3000, six dashboards: overview, services, AI, business portal and B2B, learning, logs); every service has `/metrics` (D61, D71) |
| `elk` | `docker compose --profile elk up -d` | Optional: logs in Elasticsearch (:9200) through Logstash, searched in Kibana (:5601) with saved searches; about 2.5 GB of memory (D71) |

## Demo

```bash
uv run python scripts/seed.py --reset --seed 42          # empty store, 30 days of deliveries (keeps registered businesses)
uv run python scripts/run_day.py --day 1 --manager wait   # day 1, one simulated hour per second; holds the clock
                                                          # while proposals wait for a manager
```

1. Open http://localhost:5173 → **Today's prices**: the Watchdog flags surplus milk (days 1 and 2 are rainy);
   small cuts are already applied, bigger ones wait. Approve one, or type another price to override it
   (never below the floor; below cost asks you to confirm, D64).
2. **Offers and deals** (with `--profile stretch`): loyalty offers and café deals, and the cafés' replies; the badge says whether Prompt
   Shields screened them (`Prompt Shields: off` without `AZURE_CONTENT_SAFETY_*`).
3. At 22:00 the day closes and learning runs its nightly job (`run_day.py` waits for it).
4. **Lessons**: the critic's lessons from the worst regret, as candidates. Pin one to make agents see it at once
   (checkpoint 2), or retire it.
5. Run the next day, `uv run python scripts/run_day.py --day 2 --manager wait`: proposals for matching batches cite
   the pinned lesson in their rationale.
6. **Learning curve**: regret per day with learning on and off (filled by the experiment below).
7. From the learning curve page: **Post-mortems** (per day: regret, the worst batches, the critic's lessons) and
   **Experiments** (curves from `results/` and the list of runs).

`--manager approve` approves everything as proposed, for unattended runs; `--days N` runs several days in a row.

## Experiment

```bash
uv run python scripts/experiment.py --days 10 --seed 42   # 10 days learning off, reset, 10 days learning on
```

It resets the store (`seed.py --reset`) and memory before each half, waits for each night's curve point, writes
`results/curve.json` and prints average regret on days 6-10, on vs off. The runs quoted in the docs are committed as
`results/curve_10.json` and `results/curve_30.json` (see `results/README.md`); other files in `results/` stay out of
git. To start a demo from nothing, `seed.py --reset --reset-learning` also empties memory and learning (dev only).

### Recorded demo run (D65)

```bash
uv run python scripts/seed.py --load-demo                 # the recorded seed-42 run, loaded in seconds
```

`demo/snapshot-seed42/` holds one real 10-day run (learning off, reset, learning on; real models; manager proposals
approved as proposed by `DEMO_MANAGER_EMAIL`). Loading it fills the Learning curve, Post-mortems, Lessons, the
Business page and What-if from that run; it replaces the store's data, memory and learning (registered businesses are
kept). To record a new one, run the experiment on a spare stack, then `uv run python scripts/demo_snapshot.py save`;
see `demo/snapshot-seed42/README.md`.

## Tests

```bash
make test     # pytest once per package: contracts, libs/dsd_common, every services/* (D23)
make lint     # ruff
make schemas  # re-export docs/spec/schemas/ after a contract change (CI fails on drift)
cd web && npm ci && npm test   # vitest
```

Without `make`: `uv run ruff check .`, then `cd <package> && uv run pytest -q` for each package. Database tests
use SQLite and fakeredis; set `TEST_DATABASE_URL` to run the Postgres-only ones (races, pgvector).

## Branch workflow

- `main` always passes CI (ruff, pytest for every package, no schema drift).
- Each person works on their own branch — `person-a`, `person-b`, `person-c` — or short `a/<task>`, `b/<task>`,
  `c/<task>` branches off it.
- At each checkpoint, open a pull request from your branch into `main`; your reviewer (C reviews A, A reviews B,
  B reviews C) approves it.
- Contract changes: a `docs/spec/06-decisions.md` entry, `make schemas`, and B's approval in the same PR.

## Docs

- Spec: [`docs/spec/`](docs/spec/) — start with [`00-overview.md`](docs/spec/00-overview.md)
- Plans: [`docs/plans/`](docs/plans/)
