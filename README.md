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
| B | Orchestration and web | `contracts/`, `services/orchestrator/`, `services/domain_mcp/`, `services/auth/`, `services/storefront/`, `web/` |
| C | AI and learning | `services/pricing_agent/`, `services/bundle_agent/`, `services/memory/`, `services/learning/`, `services/loyalty_agent/`, `services/b2b_agent/`, `scripts/experiment.py` |

Shared by agreement: `docs/spec/`, `README.md`, `.env.example`, `CLAUDE.md`, `.github/`. Details and reviewers:
[`docs/ownership.md`](docs/ownership.md).

## Repo map

```
contracts/          dsd-contracts: shared models (sim clock, events, a2a, api) + JSON Schema export   (B)
libs/dsd_common/    dsd-common: Redis Streams bus, db, logging                                       (A)
services/           one FastAPI service per folder, see the port table in docs/spec/00-overview.md
  simulator :8004 (A)   inventory :8002 + watchdog (A)   orchestrator :8010 (B)   domain_mcp :8101 (B)
  auth :8001 (B, stretch)   storefront :8011 (B)   pricing_agent :8201   bundle_agent :8202   memory :8005   learning :8006 (C)
  loyalty_agent :8203   b2b_agent :8204 (C, stretch)
web/                React + Vite + TypeScript manager dashboard                                      (B)
scripts/            seed.py, run_day.py (A) · experiment.py (C)
infra/              Postgres init (pgvector, one schema per service)                                 (A)
docs/spec/          the source of truth: overview, flows, events, APIs, algorithms, rules, decisions, schemas
docs/plans/         the original per-person plans (PDF)
```

## Quick start

Needs Docker, [uv](https://docs.astral.sh/uv/) and `make`.

```bash
cp .env.example .env          # fill in secrets; change DB_HOST_PORT / REDIS_HOST_PORT if taken
make up                       # docker compose up -d --build (add --profile stretch for loyalty/b2b)
curl localhost:8004/health    # simulator; also 8002, 8010, 8101, 8201, 8202, 8005, 8006
make test                     # pytest for every package (uv sync --all-packages first)
make down
```

Other targets: `make lint` (ruff), `make schemas` (re-export `docs/spec/schemas/` after a contract change).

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
