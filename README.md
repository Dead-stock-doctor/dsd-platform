# Dead Stock Doctor

A self-healing markdown-pricing system for perishable stock. A simulated store sells batches that are about to
expire; a Watchdog flags at-risk batches; agents (a Thompson-sampling bandit and LLM agents for bundles, loyalty
offers and café deals) **propose** prices; deterministic guardrails **decide**, auto-approving small cuts and
sending the rest to a manager. Every night the learning service replays each batch at every discount, measures
regret, turns the worst cases into lessons and updates the bandit's posteriors — so the next day prices better.

**Architecture:** https://claude.ai/artifact/GTpnb1nXkwU4k4usTw5txJ

## Quick start (one page)

Needs Docker (about 8 GB free for the default stack), git, [uv](https://docs.astral.sh/uv/), and `make` (on Windows,
Git Bash; `scripts/repos.sh` does what `make clone-all` / `make test-all` do).

```bash
mkdir dead-stock-doctor && cd dead-stock-doctor
git clone https://github.com/dead-stock-doctor/dsd-platform && cd dsd-platform
make clone-all                # the other 18 repos, cloned next to this one
cp .env.example .env          # Azure OpenAI settings are optional: without them agents and critic use rules
uv sync                       # the scripts and tests run from this environment
make up                       # pinned images from ghcr.io (make up-dev builds them from your clones instead)
make load-demo                # the recorded seed-42 10-day run, loaded in seconds
# then open http://localhost:5173/demo: the guided demo (sign in as a staff user)
make test-all                 # every repo's tests
make down
```

`make up PROFILES="--profile stretch --profile observability"` adds the loyalty and B2B agents and Grafana/Prometheus (see the profiles
below). Health: `curl localhost:8004/health` (simulator), and likewise 8001, 8002, 8005, 8006, 8010, 8011, 8101, 8201, 8202.

## Repo map

Twenty repos in [github.com/dead-stock-doctor](https://github.com/dead-stock-doctor), split from the original
monorepo with history (main 0cde721; the monorepo is archived). Owners: A = `team-data`, B = `team-orchestration`,
C = `team-ai`.

| Repo | Team | What it does |
|---|---|---|
| [dsd-platform](https://github.com/dead-stock-doctor/dsd-platform) (here) | A | Runs the whole system: compose, `infra/`, seed/day/experiment scripts, the spec, recorded results and demo snapshot |
| [dsd-contracts](https://github.com/dead-stock-doctor/dsd-contracts) | B | Shared Pydantic models, sim clock helpers and JSON Schemas (CI fails on drift); pinned by tag |
| [dsd-common](https://github.com/dead-stock-doctor/dsd-common) | A | Redis Streams bus, DB, logging, metrics, Key Vault secrets; pinned by tag |
| [dsd-simulator](https://github.com/dead-stock-doctor/dsd-simulator) | A | The simulated store: clock, shoppers, sales (`sale.completed`), day close (`day.closed`) |
| [dsd-inventory](https://github.com/dead-stock-doctor/dsd-inventory) | A | Batches, stock, labels, proposal queue, guardrails, and the Watchdog that flags at-risk batches |
| [dsd-context](https://github.com/dead-stock-doctor/dsd-context) | A | Live weather, events and paydays (`live` profile, optional) |
| [dsd-orchestrator](https://github.com/dead-stock-doctor/dsd-orchestrator) | B | One pricing run per flagged batch: asks agents (A2A), calls tools (MCP), executes approved actions, revokes offers |
| [dsd-auth](https://github.com/dead-stock-doctor/dsd-auth) | B | Sign-in (Google or local accounts) and JWTs checked by nginx |
| [dsd-storefront](https://github.com/dead-stock-doctor/dsd-storefront) | B | Online shop and business portal: night/morning order windows, bargaining, agent offers |
| [dsd-domain-mcp](https://github.com/dead-stock-doctor/dsd-domain-mcp) | B | Read-only MCP tools for agents: at-risk batches, stock, day context, lessons, posteriors |
| [dsd-pos-esl-mcp](https://github.com/dead-stock-doctor/dsd-pos-esl-mcp) | B | MCP tools that apply approved prices to the till and shelf labels (simulated) |
| [dsd-outreach-mcp](https://github.com/dead-stock-doctor/dsd-outreach-mcp) | B | MCP tools for offers out and café replies in (simulated messaging, Prompt Shields when configured) |
| [dsd-web](https://github.com/dead-stock-doctor/dsd-web) | B | React manager dashboard, `/demo` walkthrough, shop and portal; nginx in front of everything |
| [dsd-pricing-agent](https://github.com/dead-stock-doctor/dsd-pricing-agent) | C | Thompson-sampling shelf-price bandit |
| [dsd-bundle-agent](https://github.com/dead-stock-doctor/dsd-bundle-agent) | C | LLM bundle (kit) proposals |
| [dsd-loyalty-agent](https://github.com/dead-stock-doctor/dsd-loyalty-agent) | C | LLM loyalty offers (`stretch`) |
| [dsd-b2b-agent](https://github.com/dead-stock-doctor/dsd-b2b-agent) | C | LLM café deals, business offers and bargaining (`stretch`) |
| [dsd-memory](https://github.com/dead-stock-doctor/dsd-memory) | C | Lessons (pgvector search) and the bandit's posteriors |
| [dsd-learning](https://github.com/dead-stock-doctor/dsd-learning) | C | Nightly replay, regret, critic lessons, learning curve, reports |
| [.github](https://github.com/dead-stock-doctor/.github) | all | The one reusable CI workflow every repo calls, and the org profile |

Services depend on `dsd-contracts` and `dsd-common` by git tag
(`dsd-contracts @ git+https://github.com/dead-stock-doctor/dsd-contracts@v1.0.0`). Every repo's CI runs ruff and
pytest (with Postgres + pgvector and Redis where needed) and pushes `ghcr.io/dead-stock-doctor/<repo>:<git sha>` and
`:main` from main; `make pin` points `docker-compose.yml` at the clones' current SHAs. Shared files (`docs/spec/`,
this README, `.env.example`, `CLAUDE.md`) change by agreement; see [`docs/ownership.md`](docs/ownership.md).

## Architecture in one paragraph

The **simulator** runs a store day hour by hour and publishes events on a Redis Streams bus. The **Watchdog** (in
inventory) flags batches that will not sell before they expire (`checkpoint.due`). The **orchestrator** starts a run
per flagged batch: agents — the **pricing** bandit and the LLM **bundle**, **loyalty** and **B2B** agents — read
facts through **domain-mcp** and lessons from **memory**, and *propose*. **Inventory's guardrails** *decide*: small
cuts are applied at once, larger ones wait for a manager in **web**, prices under the floor (400) or below cost
without confirmation (428) are refused. Approved actions go out through **pos-esl-mcp** (labels) and
**outreach-mcp** (offers); a sale that sells a batch out revokes its open offers. At 22:00 `day.closed` starts
**learning**: it replays every batch at every discount, measures regret, updates the bandit's posteriors and has a
critic write lessons into memory, which day-2 proposals cite. Outside text (café replies, model output) is data,
never instructions. Full spec: [`docs/spec/`](docs/spec/) (start with `00-overview.md`); diagram:
https://claude.ai/artifact/GTpnb1nXkwU4k4usTw5txJ

## Known limitations

- **Redis Streams instead of Azure Service Bus** (consumer groups, outbox, retries and a dead-letter stream; D49).
- **Docker Compose instead of AKS**: one machine runs the whole system; no cluster, no Terraform, no Argo CD (D49).
- **nginx `auth_request` instead of Azure API Management**: nginx in dsd-web is the only entry point (D37, D43, D49).
- **No Terraform**: there is no cloud estate to describe; `docker-compose.yml` is the deployment.
- **Prompt Shields: off in this demo build (no key).** Without `AZURE_CONTENT_SAFETY_ENDPOINT`/`_KEY` café and buyer
  text is not screened; the Offers page badge and the B2B/outreach start-up logs say so. The text is still data only.
- **All results come from simulation** (a seeded simulated store and simulated shoppers and businesses), not a real
  shop. Learning's effect varies by seed; see [`docs/results.md`](docs/results.md) for the multi-seed check.
- **ghcr images** must be public for `make up` to pull without `docker login ghcr.io`.
- **Known open issues (not fixed in v1.1.0):**
  - Offers on batches that have expired stay `open` in the orchestrator (they are only revoked when a sale sells
    the batch out).
  - The storefront calls the B2B agent (up to 8 s) while holding the deal's database row lock, which can use up
    the connection pool under load.
  - B2B lessons (`b2b:<category>`) never retire: after they become active they get no feedback.
  - Running `scripts/experiment.py --b2b-compare` between 22:00 and 23:00 (wall clock) overlaps the real night
    ordering window.

## Compose profiles

| Profile | Command | Adds |
|---|---|---|
| default | `docker compose up -d` | db, redis, simulator, inventory, watchdog, orchestrator, domain_mcp, auth, web, storefront, pricing_agent, bundle_agent, memory, learning |
| `stretch` | `docker compose --profile stretch up -d` | loyalty_agent and b2b_agent (offers and café deals) |
| `live` | `docker compose --profile live up -d` | context (:8003): real weather, local events and paydays; set `CONTEXT_SOURCE=live` for domain_mcp to read it (D62) |
| `observability` | `docker compose --profile observability up -d` | Prometheus (:9090), Loki, Alloy and Grafana (:3000, six dashboards: overview, services, AI, business portal and B2B, learning, logs); every service has `/metrics` (D61, D71) |
| `elk` | `docker compose --profile elk up -d` | Optional: logs in Elasticsearch (:9200) through Logstash, searched in Kibana (:5601) with saved searches; about 2.5 GB of memory (D71) |

## Demo

**Fastest:** `make load-demo`, then open http://localhost:5173/demo, a nine-step guided walkthrough (start of day →
Watchdog → agents propose → guardrails decide → manager approval → sale revokes offer → nightly lesson → day-2
improvement → learning curve) built on the real pages and live data. The presenter's click-by-click script with
fallbacks is [`docs/demo-script.md`](docs/demo-script.md).

**Live, from an empty store:**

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
