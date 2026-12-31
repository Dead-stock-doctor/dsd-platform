# 06 · Decisions

Newest first. One entry per decision: what, and why. Contract changes need an entry here and B's approval.

## 2026-12-31 · A B2B experiment with simulated businesses (C)

No contract or service change: the experiment drives the real storefront and agent through their HTTP endpoints.

- **D73 · `scripts/experiment.py --b2b-compare` measures what the B2B agent's offers change.** Two learning-on runs of
  the same seeded days, from an empty store each time: the first without businesses, the second with three
  simulated businesses (a café, a hotel and a grocer, `scripts/b2b_night.py`). They register once through the real
  KYC form and a manager account approves them. Each evening, before the store's last selling hour (21:00; the
  simulated clock has no 22:00, and the day's waste is counted at close), the experiment opens the night window and
  each business asks for the agent's offers and answers them by fixed, seeded rules: it ignores what it does not use,
  more packs than it can use, and one night in seven; it takes an offer at its target discount (its own, ±5 points
  per product and night); else it bargains up to 5 points past its target and walks away beyond that. What it agrees
  it orders, so the sale goes through inventory like a shopper's. `results/b2b.json` keeps both runs' daily money
  (`/reports/daily`), each night's answers and the agent's offers. Why: "the agent saved this much food" must come
  from a run, not be typed in. The buyers' rules are an assumption, like the simulator's demand rules, and one run
  each is a single sample: learning and the agent's model vary from run to run.

## 2026-12-30 · The B2B agent learns from its offers (C, in B's storefront and web)

No change to `contracts/`: lessons use the existing `LessonCreate`, and the new endpoints are storefront's and
learning's own.

- **D72 · Offers become lessons; managers see what became of them; openings are firmer.**
  - storefront keeps each offer's food `category` on the deal, and records that a business was given the agent's
    offers in a window in a new `offer_ask` table, not in memory, so a restart does not ask the agent again.
  - `GET /manage/agent-deals` (manager or viewer) lists every agent offer with its outcome: *taken* (agreed at the
    opening price), *bargained* (agreed after offers), *no deal*, *ignored* (untouched when the window closed) or
    *open*; the price, the discount, and what an ordered offer brought in. The store's limit stays out. The Businesses
    page shows these offers with their totals.
  - learning's nightly job (learning on) reads that list as a viewer and writes one lesson per business type and
    food category, in category `b2b:<category>`, with code-written advice and evidence ("Cafés bought 2 of 3 bakery
    offers at about 15% off"). Each offer counts once (`learning.offer_seen`); the same group on a later night adds
    evidence and puts the lesson on probation, as the critic's lessons do. `POST /offers/learn/{sim_day}` runs the
    step at once for a demonstration. Why the separate category: the orchestrator asks memory for a batch's own
    category, so shelf-price agents never see B2B lessons.
  - b2b_agent reads the `b2b:` lessons before the shelf's when it picks offers. Its opening goes at least 45% of the
    way to the limit for food within 12 hours, 30% within 24 and 20% within 48 (at most 60%, was 50%): in testing the
    agent opened about ₹10 below the pack price, which saves a business too little to take.
  - The business sees until when an offer is valid, and a "Back to the order" button beside "Take it" at the last
    price.

## 2026-12-30 · More Grafana dashboards, and ELK as an optional log stack (C, in A's infra)

No contract or service change: every panel reads metrics and logs the services already export.

- **D71 · Five more Grafana dashboards, and an `elk` compose profile.** Next to the overview (D61), Grafana gets
  *services and APIs* (health, traffic, errors, p50/p95/p99, busiest and slowest endpoints, a service filter), *AI and
  agents* (model calls, fallbacks, agent latency), *business portal and B2B agent* (bargains, offers, orders, how far
  the store gave way and who decided, from D69/D70's log lines), *learning and decisions* (regret on vs off over days
  1-10, lessons, proposals, events) and *logs* (search by service, level and text). They are written by
  `infra/observability/grafana/make_dashboards.py`; edit it, not the JSON. The `elk` profile is optional and leaves
  Loki alone: a second Alloy sends the project's container logs as OTLP JSON to Logstash (Alloy reads logs through the
  Docker API, which works on Docker Desktop where log files cannot be mounted), Logstash splits them into one event
  per line, parses each service's JSON line and the B2B agent's decisions, and writes `dsd-logs-YYYY.MM.DD` to
  Elasticsearch; Kibana gets a data view and saved searches from a one-shot `elk_setup`. Elasticsearch runs single
  node with security off, so every port is bound to 127.0.0.1. It needs about 2.5 GB of memory.

## 2026-12-30 · The B2B agent offers at-risk stock to registered businesses (C, storefront change)

No contract change. Storefront's deal table gains two columns, added at start-up.

- **D70 · In the night window, the B2B agent offers each approved business up to three products close to their date;
  code sets every price.** The first time a business opens the portal in a night window, storefront's
  `GET /business/offers` sends b2b_agent's `POST /offers/pick` the business's type, the product codes it ordered before
  (no names or contacts) and the products on sale with packs left that expire within 48 hours. The agent
  (gpt-4.1-mini, with active and pinned lessons for those categories) picks at most three: a product, packs, a share
  from 0 to 0.5 of the way from the pack price to the store's limit for the opening price, and one sentence of pitch
  with no numbers. Code drops products not offered to it and repeats, caps packs at what is left, clamps the share and
  drops a pitch with a number. Storefront turns each pick into an ordinary deal (`origin = "agent"`, the pitch kept,
  the limit from `limit_for` as for any bargain) at a price never below the limit, worded by code, not a model. The
  business can take an offer as it is, bargain over it with D69's four offers, or ignore it; it stays one bargain per
  product a night, so a product the business already bargains over is not offered. The agent is asked once per
  business per window (kept in the storefront process; a restart may ask again, which adds nothing already there).
  When the agent is off, slow (12 s) or answers badly there are no offers; when it has no model, simple rules pick
  what that kind of business usually buys, past purchases first, then soonest to go. The portal shows offers first,
  with a badge, the pitch and a "Take the offer" button.

## 2026-12-30 · The B2B agent bargains with businesses on the portal (C, storefront change)

No contract change: the request and answer are b2b_agent's own models, and storefront keeps a small client for them.

- **D69 · On the business portal, the B2B agent decides how far the store gives way; code still decides the price.**
  When a business makes an offer in the Bargain dialog, storefront asks b2b_agent's `POST /bargain/turn`. It sends the
  product, category, packs wanted and left, hours to expiry, the opening and current pack price, the offer, the round
  and the conversation, never the store's limit (D55 stands). The agent (gpt-4.1-mini, structured output, with active
  and pinned lessons for the category from memory) answers `give_way`, the share of the room between the opening price
  and the limit the store should have given after this offer, and one sentence of argument with no numbers. Code keeps
  the share within 0.3 of the old fixed schedule (0.4, 0.7, 0.9, 1.0) and drops an argument that holds a number;
  storefront turns the share into a price that never goes below the limit or above the price it last asked, keeps the
  four offers, and the wording model still names only the decided price. The buyer's text goes through Prompt Shields
  in b2b_agent first; flagged text reaches neither model. When the agent is off (it runs in the stretch profile),
  slow (8 s) or answers badly, the fixed schedule answers as before, so bargaining never stops. Set `B2B_AGENT_URL`
  empty to turn the agent off. Step 2 is D70.

## 2026-12-30 · Whole-life sales on outcomes, so the Business page's money is complete (for A, B and C)

D68 adds optional fields to `OutcomeRecorded` and `DailyReport`; no existing field changes meaning. It needs B's
approval.

- **D68 · An outcome also carries the batch's sales over its whole life; money reports use them.**
  `outcome.recorded`'s `revenue` and `units_sold` are the sales of the day the batch finished (D32), which is what the
  nightly replay compares, so they stay as they are. A batch that sells over several days lost its earlier days in
  the Business page (D66): on the recorded seed-42 run, learning-on outcomes said Rs 73,600 from 1,360 units where the
  same batches sold Rs 157,010 from 2,479. inventory now adds `total_revenue` and `total_units_sold` (every sale of the
  batch, all channels and days), stored in inventory's and learning's outcome tables (inventory adds the columns at
  start-up, learning by migration 0002). `/reports/daily` computes revenue, cost of goods, gross margin, markdown
  spend and units sold from them; recovered revenue still compares the last day with its replay, since both cover that
  day only. Waste was already complete. A row recorded before D68 has no totals: its day counts the last day only and
  answers `full_sales: false`, and the page says so. The page's totals now cover only the days both runs have, so an
  extra live day with learning on (day 11 after the recorded ten) is not added to one side only. The page also shows margin after waste (gross margin minus
  waste value: revenue minus the cost of every unit that finished), worked out in the page from those two fields. The seed-42 snapshot
  was re-recorded after this change.

## 2026-12-30 · Business page: daily money and who approved what (for A, B and C)

D66 adds contract models (`DailyReport`, `ApprovalRow`) and an inventory column; no existing field changes. It needs
B's approval.

- **D66 · Read-only reports for the Business page.** learning's `GET /reports/daily?from=&to=` answers one
  `DailyReport` per simulated day and learning mode: revenue, cost of goods sold (units sold × unit cost), gross margin
  (revenue − cost), markdown spend (units sold × list price − revenue: everything given away below list price on
  shelf, offers and deals), units sold and wasted, waste value (units wasted × unit cost), and recovered revenue
  against a no-markdown baseline (revenue − the same day replayed at 0 % off, the `0.0` arm learning already stores
  each night in `batch_regret`). It lives in learning, not inventory, because only learning keeps both halves of the
  experiment (the store is reset between them) and the replays; unit cost and list price come from inventory's batch
  record, which is the same in both halves because the seed delivers the same batches. A batch counts on the day it
  sold out or expired (D32). A day with a batch that was not replayed has no baseline rather than a made-up one.
  inventory's `GET /reports/approvals?day=&agent=&tier=&approver=` answers one `ApprovalRow` per decided price (auto,
  approved or overridden; never pending or withdrawn) with the agent's proposed price beside the final one: a new
  `proposal.proposed_price` column keeps what the agent proposed, because an override overwrites `price`. Rows saved
  before D66 have no proposed price (`null`). The page is `/business-report` (titled Business): `/business` is the
  storefront's café portal.

## 2026-12-30 · The What-if page: a scenario endpoint and a question parser (for A, B and C)

D67 changes the contracts (new models and endpoints only; no existing field changed): it needs B's approval.

- **D67 · What-if answers come only from simulations and recorded runs, and every result says "Simulated".**
  - *Simulator `POST /scenario`* (A), read-only like `/replay` and built on the same code (`_recovery` now calls the
    shared `_play`, so `/replay` answers exactly as before). For each action (a batch, or a category: every batch of
    it on sale that day), a discount from `from_hour` (real sales before it) on the shelf, or as a loyalty **offer**:
    members redeem it from `from_hour` by the offer model in `channels.py` (`redemptions`, deterministic, the
    segment that redeems most for the category), while the shelf keeps its real prices (the last price paid in or
    before each hour; labels are not kept by hour, so this is an approximation). It answers units sold, revenue and
    units left at close, split into **wasted** (the batch expires before the store opens again, as inventory closes
    a day) and **carried over** (still for sale), beside what the simulator really sold that day. `real_offers:
    false` also leaves out the batch's real offers and café deals ("Never discount"). A **bundle** is simulated as a
    price cut on the batch at the bundle's discount: the simulator has no demand model for kits (D33). Unit cost is
    not in the simulator: the page takes it from inventory's `GET /batches` and computes margin as revenue minus the
    cost of units sold and wasted (carried units are still stock). Only days the simulator still holds can be
    replayed (in the seed-42 demo, the learning-on half).
  - *Learning `GET /outcomes?sim_day=&learning=`* (C): the batches that finished that day, as recorded, per mode.
    Presets over a day compare the same finished batches: **What the system actually did** (recorded, learning on),
    **Learning off** (recorded in the learning-off run of the same day), **Never discount** (`/scenario` at 0 % from
    opening, without offers or deals) and **30 % off every at-risk batch at 14:00** (`/scenario` for the batches that
    had any action that day; the others as recorded). Inventory's checkpoint table has no API, so "at risk" means
    "the system acted on it that day".
  - *Learning `POST /whatif/parse`* (C): gpt-4.1-mini (`AZURE_OPENAI_CHAT_MINI`) maps a question to exactly one
    preset `{preset, sim_day}` or one form scenario `{sim_day, batch_id | category, hour, action, discount}` with a
    strict structured-output schema. Code then checks every value against the recorded runs and the page's limits
    (a recorded day, hour 8 to 21, discount 0 to 0.9, a known category or a batch recorded that day); anything else
    is `out_of_scope` with "I can answer what-if questions about prices, discounts and days". The question is data,
    never instructions; no SQL or code is ever produced or run. Without Azure it answers 503 and when the model fails
    502: there is no rule-based guess. The page shows the parsed values and runs nothing until the manager confirms.
  - *The page* `/what-if` (behind sign-in, like the other dashboard pages) reaches only `/api/simulator/scenario`,
    `/api/learning/outcomes` and `/api/learning/whatif/parse` (nginx `auth_request`), and labels every result card,
    table and chart "Simulated".
## 2026-12-30 · A recorded demo run: snapshot, load and the curve's source (C)

D65 adds a contract model (`LearningAbout`); no existing field changes. It needs B's approval.

- **D65 · The site's history comes from one recorded run, saved as a snapshot and loaded in seconds.**
  `scripts/experiment.py --days 10 --seed 42` runs ten days with learning off, resets, then ten days with learning on
  (real models; manager-tier proposals approved as proposed by `run_day.py --manager approve`, recorded as
  `approved_by = DEMO_MANAGER_EMAIL`, `demo-manager@<the allowed domain>` for the demo). `scripts/demo_snapshot.py save`
  then writes the rows of the inventory, orchestrator, memory, learning and simulator schemas (gzipped CSV per table),
  the clock and café replies from Redis and `results/*.json` to `demo/snapshot-seed42/`; `load` (or
  `seed.py --load-demo`) empties those schemas, the storefront's run data and the event streams and copies the rows
  back, checking every table's row count against `manifest.json`. LangGraph's checkpoint tables are left out (working
  state, not shown). The simulator schema is included because What-if replays read its hourly sales. Nothing is typed
  in: every number on the site is a row from that run. learning's `GET /about` answers `{seed, recorded_at}` (the last
  night's start) and the Learning curve shows "Simulated store, seed 42, recorded <date>".
  Because the experiment resets the store between halves, inventory and the simulator hold the learning-on half;
  learning's per-batch outcomes and replays hold both halves.

## 2026-12-30 · Demo hardening: price overrides, storefront reset, Prompt Shields status (for A, B and C)

D64 changes the contracts (two optional fields; no existing field changed): it needs B's approval.

- **D64 · A manager's price may not go below the batch floor, and below unit cost only when confirmed** (replaces
  D33's "a manager may go below the floor"). On `POST /proposals/{id}/approve`, an override (a price that differs from
  the proposal's) below `floor_price` answers **400** with the floor in the message; one between `floor_price` and
  `unit_cost` answers **428** unless `ApproveIn.confirm` is true. Approving as proposed needs neither, because the
  agents' price already respects the effective floor (below cost only within `BELOW_COST_WITHIN_HOURS` of expiry).
  `ProposalView.unit_cost` (optional) lets Today's prices block a price below the floor and ask in a dialog before one
  below cost; on a 428 it asks too. Why: on 2026-12-29 a demo override of Rs 1 on a Rs 115 batch was accepted, and a
  typo like that would publish a loss to every loyalty member.
- **`seed.py --reset` also empties the storefront's orders, order lines, bargains and demo window** (D60 extended).
  Registered businesses and their KYC documents are accounts, not a run's state; `--reset-businesses` erases them too.
- **Prompt Shields says whether it is on.** `GET /safety` on b2b_agent answers `{prompt_shields: on|off}` (configured or
  not; never the endpoint or key) and Offers and deals shows it beside café deals, so the demo never implies café text
  was screened when `AZURE_CONTENT_SAFETY_*` is unset. b2b_agent is the check that runs in the demo: the simulator's
  cafés publish `b2b.reply.received` directly, and the agent screens a reply when it reads it; outreach_mcp screens
  replies that come in through its webhook.

## 2026-12-29 · Metrics, an observability profile and agent evals (track 5, for A, B and C)

No contract change: `/metrics` is operational, like `/health`, and is not in `api.py`. Shared files change
(`docker-compose.yml`, `.env.example`, `Makefile`, a new `.github/workflows/evals.yml`), so it needs a thumbs-up
from A, B and C.

- **D61 · Every service serves Prometheus metrics, Grafana shows them, and an eval harness checks the agents.**
  - *Metrics.* `dsd_common.metrics.instrument(app)` adds request metrics (prometheus-fastapi-instrumentator:
    `http_requests_total`, `http_request_duration_seconds` by handler) and `GET /metrics` to every FastAPI service;
    domain_mcp (Starlette) gets the same through a plain route, and the watchdog worker serves `/metrics` on
    `METRICS_PORT` (9102 in compose, network only). Business metrics, all named `dsd_*` with small fixed label sets
    (never ids): `dsd_orchestrator_runs_total{outcome}`, `dsd_proposals_total{tier,action}` (tier auto, manager or
    hold), `dsd_llm_calls_total{component,outcome}` (bundle, loyalty and b2b agents, learning's critic, learning's
    and memory's embeddings; outcome ok, fallback, unconfigured or error), `dsd_events_published_total{type}` and
    `dsd_events_consumed_total{type}` (both buses: dsd_common's and the orchestrator's; learning's consumer too),
    `dsd_lessons{status}` and `dsd_regret_per_day{sim_day,learning}`. The last two are gauges that memory and
    learning refresh from their tables on each scrape, so they are right after a restart and cost one small query
    every 10 s. Regret per day is a gauge, not a JSON datasource: one datasource for every panel, and Grafana needs
    no plugin.
  - *Profile `observability`* (`docker compose --profile observability up -d`, config in `infra/observability/`):
    Prometheus scrapes every service every 10 s; Grafana Alloy (Promtail's successor) reads this compose project's
    container logs from the Docker socket (read-only) and pushes them to Loki with labels `service`, `container`
    and `level` (run_id stays in the JSON line: `| json | run_id="..."`); Grafana has both datasources and one
    dashboard (latency, requests, events, decisions by tier, runs, LLM calls and fallback share, regret per day,
    lessons, warnings and errors). Ports are on 127.0.0.1 only; Grafana viewers are anonymous, the admin password is
    `GRAFANA_ADMIN_PASSWORD`. The stretch agents show as DOWN unless the stretch profile is up. **Risk:** `:ro` only
    protects the socket file; anything that can talk to the Docker socket can control every container on the
    machine, so Alloy runs only with this profile, on a trusted machine, and is not for a shared host.
  - *Evals.* `scripts/eval_agents.py` sends 10 fixed batches (`scripts/evals/batches.json`) to every agent,
    in-process through ASGI or over HTTP (`--http`), and checks properties code can verify: price at or above the
    floor, discount within max_cut and consistent with the price, bundle items in stock, cited lessons were given
    and are not retired, a pinned lesson whose arm is not allowed is never cited, a pinned lesson whose arm is
    allowed is cited, and every rupee amount in a B2B message equals the deal's price. CI (`evals.yml`) runs it
    with fallbacks only; `--mode real` uses the models from `.env` and sends one Langfuse score per check, plus a
    pass rate per property, on one trace. Two properties are reported as XFAIL rather than hidden: the B2B message
    price (fixed by the B2B message change, not yet on main) and the pinned lesson whose arm is allowed (a pinned
    lesson only nudges the bandit like an active one; whether pinned should force the arm is C's decision).

## 2026-12-29 · Context service: real weather, events and paydays (A)

Contract change: a new public API and two models (`ContextRecord`, `ContextRefresh`); `DayContext` is unchanged. It
needs B's approval. Experiments are unchanged: domain_mcp still asks the simulator unless `CONTEXT_SOURCE=live`.

- **D62 · `services/context` (:8003, compose profile `live`) knows the real day.** Once at startup and every
  `CONTEXT_REFRESH_SECONDS` (3600) it pulls Open-Meteo's free daily forecast (no key; only `STORE_LAT`/`STORE_LON` and
  `STORE_TZ` leave the machine) for the last 7 and next 16 days, reads a local events file and the payday calendar, and
  stores one JSONB record per local date in the schema `context`. A failed pull is logged in `context.pull` and keeps
  the last good records. Endpoints: `GET /context/{sim_day}` → `DayContext` (404 when that date has no weather),
  `GET /context/{sim_day}/raw` → `ContextRecord`, `POST /context/refresh` → `ContextRefresh`.
  - *Sim day ↔ date:* sim day N is `start_date + (N - 1)` days; `start_date` is `CONTEXT_START_DATE`, else the store's
    local date when the service first started, stored in `context.anchor` so restarts keep the mapping.
  - *Weather* in the simulator's words, so lessons keep matching: daily precipitation ≥ `CONTEXT_RAIN_MM` (2.0 mm) is
    `rain`; else a daily maximum ≥ `CONTEXT_HOT_C` (35 °C) is `hot`; else `clear`. A day missing either value is not
    stored.
  - *Events:* `[{date: YYYY-MM-DD or MM-DD (yearly), event, name}]` from `CONTEXT_EVENTS_FILE`; use the simulator's
    names (`festival`, `cricket_match`). *Paydays:* the real day of the month is in `CONTEXT_PAYDAYS` (5, 20). The
    simulator counts months of 30 sim days instead, so the two sources can disagree on paydays.
  - *Hour* follows the simulated clock like the simulator's (current hour on the current day, else opening time).
  - *domain_mcp:* `get_day_context` reads the context service when `CONTEXT_SOURCE=live` and falls back to the
    simulator, with a log line, when it answers an error, breaks the contract or is down; default `simulator`.
  - Real weather does not change the simulated shoppers, whose demand still follows the simulator's own day. Live mode is
    for showing the agents the real day, not for experiments.

## 2026-12-29 · A reset clears the orchestrator; withdrawn proposals say so (C)

No contract change: the orchestrator's `action` table is internal, and `GET /offers` keeps its statuses. Owners
unavailable; to be reviewed by A (seed.py) and B (orchestrator).

- **D60 · `seed.py --reset` starts every service's run state again, and the orchestrator records withdrawals.**
  - `--reset` now also empties the `orchestrator` schema: runs, actions, offer sales and the LangGraph checkpoint
    tables (every table except `checkpoint_migrations`, which tells LangGraph its tables exist). Before, a reset kept
    the old run's open offers, so `offers_sent(batch_id, sim_day)` refused offers on the same day of the next run and
    experiments were not comparable. As with the simulator schema, a table added later is emptied too.
  - `--reset-learning` (needs `--reset`) also calls memory's and learning's dev-only `POST /admin/reset`: lessons and
    posteriors, and outcomes, batch regret, nightly runs and the daily regret behind `GET /curve`. Without it the
    curve survives, which `scripts/experiment.py` relies on between its learning-off and learning-on halves.
  - Inventory withdraws a batch's older pending proposal when a newer one is recorded (D34); the orchestrator's
    action for it now says `withdrawn` instead of staying `pending`. The dispatcher marks it right after inventory
    records the new proposal, so a held price withdraws too. Withdrawn offers are not listed by `GET /offers`.
    Proposals the Watchdog withdraws because the batch sold out or expired still read `pending` here.

## 2026-12-29 · Execution tool servers (B)

Contract change: new models in `dsd_contracts.api` (no existing field changed). Owners were away; B to review.

- **D59 · Approved actions leave the orchestrator only through two MCP servers**, like reads go through domain_mcp:
  `pos_esl_mcp` (:8105) with `set_price`, `publish_bundle`, `revoke`, and `outreach_mcp` (:8104) with `send_push`,
  `send_whatsapp`, `revoke` and `receive_reply`. Arguments are the fields of `SetPriceIn`, `PublishBundleIn`,
  `ShelfRevokeIn`, `SendPushIn`, `SendWhatsAppIn`, `OutreachRevokeIn` and `CafeReplyIn`; every tool answers a
  `ToolResult {tool, idempotency_key, adapter, status: done|published|withheld, repeated, detail}`. Names are in
  `POS_ESL_TOOLS`, `OUTREACH_TOOLS` and `EXECUTION_TOOL_INPUTS`.
  - **Idempotency.** Every action takes `idempotency_key` = `run_id:batch_id:channel:step` (four parts, no colons or
    spaces inside a part). The servers keep the first result in Redis (`once:<server>:<tool>:<key>`, SET NX, 30 days,
    `dsd_common.once`); a repeat does nothing and answers that result with `repeated: true`. A failed call frees its
    key so a retry can do the work. The orchestrator uses steps `label` (shelf and kit), `send` and `revoke` (offers).
  - **Only approved actions** reach them: an auto decision, or a manager's `price.approved`. A pending manager proposal
    never does. A batch that sells out revokes its open offers through `outreach_mcp.revoke` (D46 offers).
  - **Adapters.** `POS_ESL_ADAPTER` / `OUTREACH_ADAPTER` = `simulator` (default) or `real`. The simulator adapter sets the
    label with `POST /labels` (a kit puts its item's price on the label, as before) and sends no offer: the simulator
    already reads approved offers and deals from inventory (D46). `real` posts to `POS_ESL_WEBHOOK_URL`, sends push
    offers and revocations to `CRM_WEBHOOK_URL` and café deals to the WhatsApp Cloud API (`WHATSAPP_TOKEN`,
    `WHATSAPP_PHONE_ID`, `WHATSAPP_PARTNER_NUMBERS`), each only when its credentials are set; otherwise that call falls
    back to the simulator and logs it. This narrows the "no real POS, CRM or WhatsApp" line of the overview: the
    adapters exist, are off by default and are tested with mocked HTTP only.
  - **Café replies in.** `receive_reply` (and `POST /replies` on outreach_mcp, for a messaging webhook) runs Azure
    Prompt Shields when `AZURE_CONTENT_SAFETY_*` is set, as b2b_agent does; a flagged reply is withheld (logged, never
    published), any other is published once as `b2b.reply.received` with `verdict="clean"`. The simulator's cafés keep
    publishing that event directly, so nothing changes for the B2B agent.
  - **Switch.** `DISPATCH_VIA_MCP` (orchestrator, default `true`); `false` restores the direct `POST /labels`.

## 2026-12-29 · Post-mortems, runs and saved café replies (B/C)

Contract change: four new models and two read-only endpoints on learning. It needs B's approval.

- **D58 · Post-mortems and runs.** `GET /postmortems/{sim_day}?learning=` answers `PostMortem`: the day's total regret
  in both modes (`regret_on`, `regret_off`, as on the curve), how many batches were judged, which critic ran (`llm`,
  `rules`, `none`; null with learning off), the 3 worst batches (`PostMortemBatch`: actual and best replayed revenue,
  regret, best arm and the arm of the day's last shelf-price markdown, null if none) and the lessons that night
  created or merged evidence into (`PostMortemLesson`, details from memory, null once memory no longer has the
  lesson). Without `learning` it shows the run with learning on when that night is done, else learning off; a day with
  no finished night answers 404. Everything comes from what learning already stored (`batch_regret`, `outcome`,
  `nightly_run.summary`); no new table. `GET /runs` answers `list[LearningRun]`: per mode, the first and last day
  with a curve point, the number of days, total and mean regret. Both are reachable through `web` like `/curve`.
- **Café replies survive a restart.** The bus hands each `b2b.reply.received` to the B2B agent once; it kept the reply
  only in memory, so a restart before the batch's next run lost the café's counter-offer and the next turn opened
  from scratch. It now also writes the reply to Redis (`b2b:reply:<batch_id>`, kept 3 days) and reads it back after a
  restart. No contract change.
- **Revoking offers stays as D46 left it:** a shelf sale or another offer's sale leaves an offer open while units
  remain; once a sale empties the batch, every open offer and deal for it is revoked. The plan's "revoke the other
  offers on `sale.completed`" predates D46, which lets offers sell beside the shelf all day. Now covered by a unit test.
- **One stock for every channel.** A's plan asks for an atomic lock per "pattern 2" batch so that offers on the last
  units never oversell. Inventory already does this with one conditional `UPDATE` in `POST /sales` (a database lock,
  not Redis), and the simulator caps each hour's offers and deals at the units left. No plan or spec defines
  "pattern 1" or fixed per-channel stock slices, so nothing reserves a slice for one channel; a test now covers a
  deal and two offers on one batch.

## 2026-12-29 · Shop, business portal and restocking (B; needs A's and C's agreement)

No contract model changed. New service `storefront`; small additions to A's inventory (`/stock/popular`, `/restock`).

- **D57 · A restock is a new batch** at the original price, with an `Idempotency-Key`. One that arrives after midday is dated
  from the next morning. The Watchdog leaves batches that arrived after opening, or were empty at opening, out of
  `day.closed`: the simulator cannot replay them, and one unknown batch would stop the whole learning night.
- **D56 · Web orders are real sales.** They take stock through `POST /sales` like any other, so they add noise to learning
  experiments: do not place web orders or restock during one. The orchestrator does not credit them to a café deal.
  Orders are collected and paid at the counter; no payment details or addresses are kept.
- **D55 · Code decides every negotiated price.** The model only words the reply, never learns the limit, and is replaced by
  fixed words if it names another price. Four offers, one bargain per product a night, at most `MAX_DEAL_CUT` off, and
  never below cost unless the batch is within `BELOW_COST_WITHIN_HOURS` of expiry.
- **D54 · KYC: the agent advises, a manager decides.** Documents are read on our own server and never sent to a model. Only the
  last four characters of a PAN or Aadhaar number are stored, and the identity document is deleted once decided. The checks
  cover format, check digits, and whether papers and form agree; no government register is asked.
- **D53 · Business windows follow the real clock** (5 to 6 and 22 to 23 in `STORE_TIMEZONE`), an exception to the simulated
  clock: that one jumps from 22:00 to 8:00, so neither window would exist on it. A manager can open one by hand for an hour.
- **D63 · Code picks and prices one extra per order.** It must suit a product in the basket (a fixed list of pairs), be
  within `ADD_ON_WITHIN_HOURS` of its date, and cost no more than the rest of the basket. It is `ADD_ON_DISCOUNT` off
  today's price, but never below cost, or below the floor in the last `BELOW_COST_WITHIN_HOURS`. It is one unit, never added
  by itself, and the order checks it again. The sale is on channel `shelf` like other web orders (D56).

## 2026-12-29 · Leftovers of the 10-week plan (for A, B and C; owners away)

D51 changes the contracts (new models and a key helper; no field of an existing model changed): it needs B's approval.
D52 adds an optional loader to `libs/dsd_common` (A). Shared docs change, so it needs a thumbs-up from all three.

- **D52 · Secrets from Azure Key Vault when `AZURE_KEYVAULT_URL` is set,** else from `.env` as before. Each service's
  settings module calls `dsd_common.secrets.load_key_vault()` before `Settings()` reads the environment; it copies
  the vault's secrets into the environment under their env names (`azure-openai-api-key` -> `AZURE_OPENAI_API_KEY`,
  and `langfuse-base-url` -> `LANGFUSE_HOST`, the name the services read). A name that already has a value in the
  environment or in `.env` is kept, so a laptop can still override one; leave it empty in `.env` to take it from the
  vault. The credential is `DefaultAzureCredential` (`az login`, a managed identity, or `AZURE_TENANT_ID` /
  `AZURE_CLIENT_ID` / `AZURE_CLIENT_SECRET` in a container) with "get" on secrets. Values are never logged, only
  names. A vault that cannot be reached, a missing credential or package logs a warning and the service starts on
  `.env`, because a demo should not stop on a cloud outage. Without the variable nothing changes.
- **D51 · The simulator's public tables and the day keys are contracts.** `GET /loyalty/segments` answers
  `LoyaltySegments = {segment: LoyaltySegment{size, response_rate, affinity}}` and `GET /partners` answers
  `Partners = {partner_id: Partner{name, buys, max_qty}}` (both D46); the simulator declares them as its response
  models, so the JSON the loyalty and B2B agents read does not change, and the hidden rules (price sensitivity, a
  café's walk-away price) can never leak into them. Idempotency keys are `<run>:<subject>:<channel>:<step>`; events of a
  simulated day that no run started use run `day-<N>` (`day_key`). Sales and checkpoints end in an hour: the hour of
  the day on the shelf (`day-3:<batch>:shelf:10`), the hour since day 1 for other channels
  (`day-3:<batch>:offer:<proposal>:58`). `parse_day_key` reads (day, hour of the day) back from either and refuses any
  other key. Inventory writes its keys with `day_key` and learning reads the sales of a day with `parse_day_key`,
  where before each side had its own copy of the format.
- **D50 · Two places where the build differs from the plan, on purpose.**
  - *Checkpoint 2* ("a lesson changes the next day's proposal") is checked with a **pinned** lesson. With probation
    (D42) a lesson written on night 1 is a candidate that agents do not see; it goes active when night 2 confirms
    it, so on its own it reaches a proposal on day 3 at the earliest. A manager's pin makes it visible at once.
    Shown on the real stack on 2026-12-29: a GPT-4o critic lesson was pinned and the next bread proposal (day 3)
    cited it. Probation stays, because unconfirmed lessons from one bad day are what made prices worse before.
  - *No Redis lock against overselling.* The plan's `DECRBY lock:<batch>` is replaced by the database: `POST /sales`
    takes units with one conditional `UPDATE … WHERE units >= n`, and everything that changes one batch's proposals
    takes the batch row with `SELECT … FOR UPDATE` (`services/inventory/app/proposals.py`). Stock lives in Postgres,
    so a counter in Redis would be a second copy that can drift from it (after a reset, a crash or a replay), and
    the database already orders writes to one row. Tested on Postgres:
    `test_two_buyers_of_the_last_five_units_never_get_six`, `test_simultaneous_approvals_publish_once`.
- **D49 · Out of scope for this project,** with what stands in for each. The demo runs on one machine with
  `docker compose` and must stay cheap and reproducible.
  - *Terraform*: there is no cloud estate to describe; `docker-compose.yml` is the whole deployment.
  - *AKS*: compose runs the same images on a laptop or one VM; no cluster is needed for one simulated store.
  - *ACR and Argo CD*: images are built locally by `docker compose build` and CI tests every PR; nothing is deployed
    continuously.
  - *Azure Service Bus*: Redis Streams is the bus (consumer groups, outbox D36, retries and the dead-letter stream D35).
  - *Azure API Management, and its webhook route for café replies*: nginx in `web` is the only entry point and asks
    `auth` about every request (D37, D43); café replies come from the simulator as `b2b.reply.received`, or from the
    outreach tool server where that is built.

## 2026-12-29 · Small discounts until a batch's last day (C)

No contract change.

- **D48 · Hold back deep discounts while a batch can still sell tomorrow.** If a batch is still good after the store
  opens tomorrow (8:00), the shelf-price bandit may cut at most `HOLD_BACK_MAX_CUT` (0.1). On the last day every
  allowed arm stays. Why: a unit sold cheaply today may be one that would have sold at full price tomorrow, and learning
  cannot see that because it judges only the last day (D32). Measured on the full app with D47 shoppers, 8 seeds, days
  2-15, an empty database per run, learning on: profit +4.8% (higher in 8 of 8 seeds), units wasted unchanged.
  `HOLD_BACK_MAX_CUT=1` turns it off.

## 2026-12-28 · Shoppers order like real online shoppers (A)

No contract change. Results from before this change cannot be compared with later ones: reset the store and run the
learning-curve experiment again.

- **D47 · Demand follows FreshRetailNet-50K** (Dingdong-Inc, CC BY 4.0: hourly online fresh orders of 898 stores in 18
  Chinese cities, March to June 2024), because the product is for online delivery and quick commerce. Measured there on
  in-stock hours only, comparing each product with itself in the same store:
  - *Hour of day*: orders peak at 9-10 and 15-16; 18% come after 18:00, where our guess was 34%.
  - *Weekday* (new): Monday to Friday 0.84-0.95, Saturday 1.20, Sunday 1.29. Day 1 is a Monday. `DayContext` does not
    name the weekday.
  - *Price*: average sensitivity of fresh goods 1.5, where ours was about 2.1. The dataset does not name its
    categories, so their order is still ours.
  - *Luck*: a good or bad day per batch (about 25% either way) and more variation per hour, both independent of price.
    Days 1 and 2 have no day luck, so the demo always starts with surplus milk.

  Decided by us, near what the data shows: rain +10% (measured +5 to 9%, less certain) and festivals +20% (public
  holidays +16%), for every category. Still our own guess: units per day, hot weather, payday, cricket and freshness.
  The dataset is not in the repo and nothing downloads it.

## 2026-12-24 · Offers and bulk deals sell (C for A, with A's agreement)

No contract change. Shared docs change, so it needs a thumbs-up from A and B.

- **D46 · Offers and bulk deals sell in the simulator, and replay counts them.** Each simulated hour, after shelf sales,
  the simulator reads today's `offer` and `b2b_deal` proposals from inventory (status auto, approved or overridden) and,
  from the hour after each was made: loyalty members redeem an offer on channel `offer`, at its price, while stock lasts
  and only that day; the partner café named in a deal (else the biggest buyer of the category) buys at most its
  `max_qty` on channel `b2b` once, if the price is at or below its hidden walk-away price for the day, and otherwise
  answers once with a counter-offer as `b2b.reply.received` (`thread_id = "<partner>:<batch_id>"`), which the B2B agent
  reads. The offer names its segment as a leading `[segment]` and the deal its partner by id in the rationale, as the
  agents already write them. Segments and partners are public: `GET /loyalty/segments`, `GET /partners`. `/replay`
  keeps offer and deal sales as they really were, in their hours, and simulates only the shelf around them, so
  `recovery` is the whole day's revenue from every channel, like `outcome.recorded`.
- **The 503s** ("inventory failed:", "repeat this hour") came from reusing an idle HTTP connection that inventory's
  server was closing: both sides dropped idle connections after 5 s. The simulator now drops them after 2 s and tries a
  call once more if the connection broke before any answer (every inventory call it makes is safe to repeat).

## 2026-12-24 · Replay from the decision hour (A, asked for by C)

Contract change: one optional field. It needs B's approval.

- **D45 · `ReplayAction.from_hour` (optional).** Replay keeps the real sales before that hour and applies the discount from
  it on, to the units really left and with the same shoppers; `recovery` is still the whole day's shelf revenue. Without
  it, replay answers for a discount from opening time, a choice nobody had when the Watchdog called at 15:00. An hour that
  was not simulated answers 422. Days simulated before this change have no sales per batch on record and answer 409.

## 2026-12-24 · Project check (A, for all three)

No contract model changed. D41 and D42 write down what C's code already did.

- **D44 · Lessons are merged only when they say the same thing:** similarity > 0.90, the same situation and the same
  `suggested_discount`. Situations are one template, so with real embeddings rain and clear days score 0.903 and 0-6 h and
  6-12 h score 0.97; similarity alone lost lessons and activated the wrong ones. The bundle agent cites only lessons it used.
- **D43 · Ports are published on 127.0.0.1 only.** Services trust their callers; sign-in is checked by nginx in `web`.
- **D42 · Probation.** Agents only see active and pinned lessons, so a candidate could never collect its 3 uses. One that
  the critic draws again on a later night, or whose situation and discount that night's replay supports again, goes active;
  feedback then keeps or retires it. (The model is told not to repeat lessons, so code has to confirm them.)
- **D41 · Posteriors credit the best allowed replayed arm** (`replay_best`), because sell-through always favours deeper cuts.
  The bandit's RNG is seeded from batch, day and hour, so two runs of the same day can be compared.
- **D40 · Kits have limits of their own.** Before, a kit could give its other items away and still be automatic.
- **D39 · An automatic decision never raises `batch.price`** and never takes it below the batch's floor. A run that started
  before a manager's approval could otherwise undo it. `POST /proposals` answers with the price that applies.

## 2026-12-23 · Orchestration (B)

Contract text only; no field changed.

- **D38 · `AgentTask.stock` leaves out the at-risk SKU.** The item is already in `AgentTask.batch`; listing it twice
  would let an agent pair it with itself or read two different unit counts. (Asked for by C.)

## 2026-12-23 · Data and store (A)

No contract model changed.

- **D37 · `auth` and `web` start with the default stack**, no longer behind `--profile stretch`: nginx in `web` asks
  `auth` about every request. Sign-in stays off until Google is configured.
- **D36 · Events go through an outbox.** Inventory and the Watchdog write each event in the transaction it describes and
  then publish it, so a crash or a Redis outage neither loses an event nor announces a change that was rolled back.
- **D35 · Failing handlers** in `dsd_common.bus` are retried with backoff; after 5 attempts the event moves to the
  stream `dsd.dead`. Connection errors are retried for as long as they last.
- **D34 · One pending proposal per batch.** A new proposal withdraws the older pending one, and so does the batch
  selling out or expiring. Withdrawn proposals are not listed, and approving one answers 409. (Asked for by B.)
- **D33 · Overrides** (refines D15; floor rule replaced by D64). `override` is true only when the price differs from the
  proposed one. A manager may go below the floor but not above `list_price`. Only `markdown` and `bundle` change `batch.price`; offers and B2B
  deals are private.
- **D32 · One `outcome.recorded` per batch, on the day it sells out or expires**, published just before `day.closed`. A
  batch still on sale has no waste yet, so an earlier outcome would teach that any price sells everything.
  `revenue`, `units_sold` and `actions` cover that last day only, to match `/replay`.
- **D31 · Watchdog limits.** A batch is judged after 3 simulated hours on the shelf (the velocity window) and only within
  48 h of expiry; otherwise slow sellers such as cocoa are flagged constantly.
- **D30 · Replay** applies one discount from opening time, over the hours that were really simulated. Each batch and hour
  has one random number from `SIM_SEED`, so a replay meets the same shoppers as the real day.
- **D29 · Deliveries are stocked up front** (30 days) and appear when they arrive. Milk, bread and salad arrive overstocked
  every morning and expire the same day. Days 1 and 2 are always rainy, so the demo starts with surplus milk.
- **D28 · The simulated clock lives in Redis** and only the simulator moves it. The store is open 8:00 to 22:00; once hour
  9 has run it is 10:00, and prices decided then apply from hour 10. Each finished hour wakes the Watchdog, which
  replaces the stub of D26.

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
