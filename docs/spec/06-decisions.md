# 06 · Decisions

Newest first. One entry per decision: what, and why. Contract changes need an entry here and B's approval.

## 2026-12-23 · Bootstrap (filled where the brief was silent)

- **D27 · Compose host ports are overridable.** `db` and `redis` publish `${DB_HOST_PORT:-5432}` and
  `${REDIS_HOST_PORT:-6379}` (two extra `.env.example` lines), so a laptop already running Postgres/Redis can
  still `make up`. Services talk to each other inside compose on the default ports.
- **D26 · Watchdog stub stays up.** `python -m app.watchdog` logs a TODO and sleeps, so `docker compose ps` shows it running.
- **D25 · Docker images copy the whole repo** (filtered by `.dockerignore`) and run
  `uv sync --frozen --no-dev --package dsd-<service>`: simplest way to install the workspace sources.
- **D24 · Services are virtual workspace members** (no build system): only their dependencies are installed;
  `uvicorn app.main:app` runs from the service folder.
- **D23 · Tests run once per package** (`make test` loops over `contracts`, `libs/*`, `services/*`), because every
  service has a top-level `app` package and one pytest process cannot import eleven of them.
- **D22 · LF line endings** enforced with `.gitattributes`; `ruff` ignores E501 (line length).
- **D21 · Shared agent fixture** `services/pricing_agent/tests/fixtures/task_milk.json` (copied into each agent's tests).
- **D20 · `MCP_TOOLS`** in `dsd_contracts.api` lists the domain_mcp tool names; domain_mcp has no HTTP endpoints besides `/health`.
- **D19 · Generic `Ack {ok}`** for `POST /sales` (201) and `POST /admin/reset`, where the brief names no response.
- **D18 · Response shapes the brief left open:** `HourResult {sales}`; `RunView {run_id, status: running|decided|failed,
  proposals, decision: ProposalView?}`; `NightlyResult {sim_day, status: done|skipped}`; `POST /mode` echoes `ModeIn`.
- **D17 · `BatchRecord.status`** is `active | sold_out | expired`; "at risk" is a query filter, not a status.
- **D16 · `ProposalCreate`** = the `Proposal` fields + `proposal_id, run_id, tier, status (pending|auto),
  idempotency_key, sim_day, sim_hour`. `ProposalView` widens `status` to `pending|approved|overridden|auto`.
- **D15 · `ApproveIn.price = None`** approves as proposed; a value is an override (`price.approved.override = true`).
- **D14 · Lessons over HTTP:** `LessonCreate {situation, advice, evidence="", suggested_discount?, category?}`;
  `LessonView` = `Lesson` + `evidence, category, times_used`.
- **D13 · `Label.updated_at` and `ProposalView.created_at` are simulated times** (`sim_time`).
- **D12 · `Event.occurred_at` is wall-clock metadata** (default `now(UTC)`, overridable in `make_event`); all business
  time is simulated and lives in the payload (`sim_day`, `sim_hour`).
- **D11 · `posterior_key` writes the arm in whole percent** (`0.2` → `20`) so keys stay readable and stable.
- **D10 · `expiry_bucket` puts negative hours (already expired) in `0-6`.**
- **D9 · Contract base class `Strict`** (in `a2a.py`) carries `extra="forbid"`; `payload_of(event)` parses a payload.

## 2026-12-23 · Seeded by the bootstrap brief

- **D8 · `X-User-Email` header** identifies the approving manager on `POST /proposals/{id}/approve` (auth is stretch).
- **D7 · `ActionRecord` carries `category`, `sim_hour` and `hours_to_expiry`** so learning can rebuild each
  action's posterior key without calling inventory.
- **D6 · `agent` field on `price.proposed`** (optional) so the manager UI shows who proposed it.
- **D5 · Curve values are nullable:** `CurvePoint {sim_day, regret_on?, regret_off?}` — a day may exist in one mode only.
- **D4 · `situation_text(batch, context)`** is the one deterministic phrasing used to write and search lessons:
  `"dairy | 6-12h to expiry | rain | event=none | payday=no"`.
- **D3 · `GET /posteriors?keys=a&keys=b`** uses repeated `keys=` parameters; unknown keys are omitted (= Beta(1, 1)).
- **D2 · Auto-approved decisions go through `POST /proposals` with status `auto`**, so inventory and
  `outcome.recorded` see every action without a new event type.
- **D1 · Money and limits:** `list_price` is the base for limits and arms; `Proposal.price` is per unit of the
  at-risk batch (also in a bundle) and `bundle_price` is the whole kit; the orchestrator computes `limits.floor_price`.
- **D0 · Conventions:** one Redis stream field `event`; sim epoch `2026-01-01T00:00Z` = day 1, hour 0; all
  percentages are fractions and no field name ends in `_pct`.
