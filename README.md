# Dead Stock Doctor

A self-healing markdown-pricing system for perishable stock. A simulated store sells batches that are about to
expire; a Watchdog flags at-risk batches; agents (a Thompson-sampling bandit and LLM agents for bundles, loyalty
offers and café deals) **propose** prices; deterministic guardrails **decide**, auto-approving small cuts and
sending the rest to a manager. Every night the learning service replays each batch at every discount, measures
regret, turns the worst cases into lessons and updates the bandit's posteriors — so the next day prices better.

**Architecture:** https://claude.ai/artifact/GTpnb1nXkwU4k4usTw5txJ

## Team and ownership

One repo per service in the [dead-stock-doctor](https://github.com/dead-stock-doctor) organisation, split from the original monorepo with history
(main 0cde721). This repo, **dsd-platform**, runs the whole system and holds the spec.

| Person | Role | Team | Repos |
|---|---|---|---|
| A | Data and store | `team-data` | [dsd-common](https://github.com/dead-stock-doctor/dsd-common), [dsd-simulator](https://github.com/dead-stock-doctor/dsd-simulator), [dsd-inventory](https://github.com/dead-stock-doctor/dsd-inventory) (+ Watchdog), [dsd-context](https://github.com/dead-stock-doctor/dsd-context), dsd-platform (compose, `infra/`, `scripts/seed.py`, `scripts/run_day.py`, `scripts/demo_snapshot.py`, `demo/`) |
| B | Orchestration and web | `team-orchestration` | [dsd-contracts](https://github.com/dead-stock-doctor/dsd-contracts), [dsd-orchestrator](https://github.com/dead-stock-doctor/dsd-orchestrator), [dsd-domain-mcp](https://github.com/dead-stock-doctor/dsd-domain-mcp), [dsd-pos-esl-mcp](https://github.com/dead-stock-doctor/dsd-pos-esl-mcp), [dsd-outreach-mcp](https://github.com/dead-stock-doctor/dsd-outreach-mcp), [dsd-auth](https://github.com/dead-stock-doctor/dsd-auth), [dsd-storefront](https://github.com/dead-stock-doctor/dsd-storefront), [dsd-web](https://github.com/dead-stock-doctor/dsd-web) |
| C | AI and learning | `team-ai` | [dsd-pricing-agent](https://github.com/dead-stock-doctor/dsd-pricing-agent), [dsd-bundle-agent](https://github.com/dead-stock-doctor/dsd-bundle-agent), [dsd-loyalty-agent](https://github.com/dead-stock-doctor/dsd-loyalty-agent), [dsd-b2b-agent](https://github.com/dead-stock-doctor/dsd-b2b-agent), [dsd-memory](https://github.com/dead-stock-doctor/dsd-memory), [dsd-learning](https://github.com/dead-stock-doctor/dsd-learning), and here `scripts/experiment.py`, `scripts/b2b_night.py`, `scripts/eval_agents.py`, `results/` |

Shared by agreement: `docs/spec/`, `README.md`, `.env.example`, `CLAUDE.md` here, and the org's CI in
[dead-stock-doctor/.github](https://github.com/dead-stock-doctor/.github). Details and reviewers: [`docs/ownership.md`](docs/ownership.md).
Out of scope, and what replaces each: Terraform, AKS, ACR / Argo CD, Azure Service Bus, API Management (D49).
Secrets come from `.env`, or from Azure Key Vault when `AZURE_KEYVAULT_URL` is set (D52).

## Repo map

```
dsd-contracts       shared models (sim clock, events, a2a, api) + schemas/ (JSON Schema, CI fails on drift)  (B)
dsd-common          Redis Streams bus, sim clock, db, logging, Key Vault secrets                            (A)
dsd-<service>       one FastAPI service per repo, each with its Dockerfile, README (port, endpoints) and CI
dsd-web             React + Vite + TypeScript manager dashboard (nginx in front of the services)            (B)
dsd-platform (here)
  docker-compose.yml  the stack from the pinned ghcr.io/dead-stock-doctor images; compose.dev.yml builds clones
  scripts/            seed.py, run_day.py, demo_snapshot.py (A) · experiment.py, b2b_night.py, eval_agents.py (C)
  infra/              Postgres init, Prometheus/Loki/Grafana, ELK                                           (A)
  demo/               the recorded seed-42 demo run (`make load-demo`)
  results/            recorded experiment results (C)
  docs/spec/          the source of truth: overview, flows, events, APIs, algorithms, rules, decisions
  docs/plans/         the original per-person plans (PDF)
```

The services depend on `dsd-contracts` and `dsd-common` by git tag
(`dsd-contracts @ git+https://github.com/dead-stock-doctor/dsd-contracts@v1.0.0`); a new contract version is a new tag that each service moves to.
Every repo's CI calls one shared workflow in `dead-stock-doctor/.github` and pushes
`ghcr.io/dead-stock-doctor/<repo>:<git sha>` (and `:main`) from main.

## Quick start

Needs Docker, git, [uv](https://docs.astral.sh/uv/) and `make` (on Windows without `make`, run the commands the
Makefile shows; `scripts/repos.sh` runs in Git Bash).

```bash
mkdir dead-stock-doctor && cd dead-stock-doctor
git clone https://github.com/dead-stock-doctor/dsd-platform && cd dsd-platform
make clone-all                # every other repo, next to this one
cp .env.example .env          # fill in secrets; change DB_HOST_PORT / REDIS_HOST_PORT if taken
uv sync                       # the scripts and tests run from this environment
make up                       # the pinned images (make up-dev builds them from the clones instead)
curl localhost:8004/health    # simulator; also 8002, 8010, 8101, 8201, 8202, 8005, 8006
make down
```

Without Azure OpenAI settings the agents and the critic fall back to rules, so the stack still runs end to end.

### Compose profiles

| Profile | Command | Adds |
|---|---|---|
| default | `docker compose up -d` | db, redis, simulator, inventory, watchdog, orchestrator, domain_mcp, auth, web, storefront, pricing_agent, bundle_agent, memory, learning |
| `stretch` | `docker compose --profile stretch up -d` | loyalty_agent and b2b_agent (offers and café deals) |
| `live` | `docker compose --profile live up -d` | context (:8003): real weather, local events and paydays; set `CONTEXT_SOURCE=live` for domain_mcp to read it (D62) |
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
make test-all   # every repo (uv: ruff + pytest; dsd-web: npm lint + test), then this one's script tests
make test       # this repo only: the scripts' tests (they load dsd-inventory from its clone)
make lint       # ruff
cd ../dsd-contracts && uv run python -m dsd_contracts.export   # re-export schemas/ after a contract change
```

Database tests use SQLite and fakeredis; set `TEST_DATABASE_URL` (and `DATABASE_URL`, `REDIS_URL`) to run the
Postgres-only ones (races, pgvector), as CI does.

## Branch workflow

- `main` in every repo is protected: CI must pass and one review is needed (CODEOWNERS asks the owning team).
- Work on short branches (`a/<task>`, `b/<task>`, `c/<task>`) and open a pull request in the repo you changed.
- A change across repos: merge the provider first (e.g. a new dsd-contracts tag), then the users, then
  `make pin` here so the stack runs the new images.
- Contract changes: a `docs/spec/06-decisions.md` entry here, the schema export in dsd-contracts, a new tag, and
  B's approval.

## Docs

- Spec: [`docs/spec/`](docs/spec/) — start with [`00-overview.md`](docs/spec/00-overview.md)
- Plans: [`docs/plans/`](docs/plans/)
