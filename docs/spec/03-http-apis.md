# 03 · HTTP APIs

Source: `contracts/dsd_contracts/api.py` (models + this list in its docstring) · JSON Schemas: [`schemas/`](schemas/).
Every service also answers `GET /health` → `{"service": "<name>", "status": "ok"}`.

## simulator (A, :8004)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/day/{day}/context` | – | `DayContext` |
| POST | `/day/{day}/hour/{hour}` | – | `HourResult {sales}` (also posts the sales to inventory) |
| POST | `/labels` | `LabelIn {batch_id, price}` | `Label` |
| GET | `/labels` | – | `list[Label {batch_id, price, updated_at}]` |
| POST | `/replay` | `ReplayRequest {sim_day, actions: [{batch_id, discount, from_hour?}]}` | `ReplayResponse {batches: [{batch_id, recovery}]}`; with `from_hour`, real sales before it and the discount from it on; offer and deal sales stay as they were (D46) |
| GET | `/loyalty/segments` | – | `LoyaltySegments` = `{segment: {size, response_rate, affinity: [category]}}` (D46, D51) |
| GET | `/partners` | – | `Partners` = `{partner_id: {name, buys: [category], max_qty}}` (D46, D51) |
| POST | `/scenario` | `ScenarioRequest {sim_day, actions: [{batch_id \| category, discount, from_hour?, channel: shelf\|offer}], real_offers}` | `ScenarioResponse {sim_day, simulated: true, batches: [ScenarioBatch {batch_id, sku, category, list_price, price, discount, channel, from_hour, units_open, simulated, actual}]}`; each outcome is `{units_sold, revenue, units_left, units_wasted, units_carried}`; read-only like `/replay` (D67) |

## context (A, :8003, profile `live`, D62)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/context/{sim_day}` | – | `DayContext` from real weather, local events and paydays; 404 when that date has no weather |
| GET | `/context/{sim_day}/raw` | – | `ContextRecord {sim_day, date, weather, event, is_payday, raw, fetched_at}` |
| POST | `/context/refresh` | – | `ContextRefresh {ok, days, error?}`; also runs at startup and every `CONTEXT_REFRESH_SECONDS` |

## inventory (A, :8002)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/stock` | – | `list[StockItem]` |
| GET | `/stock/popular?days=7` | – | `[{sku, units}]`, most sold first |
| POST | `/stock/{sku}/restock` | `{units: 1..1000}` + header `Idempotency-Key` | `BatchRecord` (201), a new batch at the original price |
| GET | `/batches?at_risk=bool` | – | `list[BatchRecord]` (Batch + `status`) |
| GET | `/batches/{batch_id}` | – | `BatchRecord` |
| POST | `/sales` | `SaleIn {batch_id, units, price, channel, sim_day, sim_hour}` | `Ack` (201) |
| GET | `/proposals?status=pending\|approved\|overridden\|auto` | – | `list[ProposalView]` |
| POST | `/proposals` | `ProposalCreate` (every decision; `status="auto"` updates `batch.price` at once) | `ProposalView` (201) |
| POST | `/proposals/{id}/approve` | `ApproveIn {price?, confirm?}` + header `X-User-Email` | `ProposalView`; an override below `floor_price` is **400**, below `unit_cost` without `confirm` is **428** (D64) |
| GET | `/reports/approvals?day=&agent=&tier=&approver=` | – | `list[ApprovalRow]`: decided prices with proposed and final price, override, approver, lessons (D66) |

`ProposalView` = `ProposalCreate` + `sku, current_price, list_price, floor_price, status, created_at`.

## orchestrator (B, :8010)
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/runs` | `RunCreate {batch_id}` | `RunView {run_id, status, proposals, decision}` (201) |
| GET | `/runs/{run_id}` | – | `RunView` |

## domain_mcp (B, :8101) — MCP tools, not HTTP
`get_at_risk_batches`, `get_stock`, `get_day_context`, `get_lessons`, `get_posteriors`. `get_day_context` asks the
simulator, or the context service when `CONTEXT_SOURCE=live` (falling back to the simulator, D62).

## pos_esl_mcp (B, :8105) and outreach_mcp (B, :8104) — MCP tools, not HTTP (D59)
Every action takes `idempotency_key` (`run_id:batch_id:channel:step`) and answers `ToolResult`; a repeat is a no-op.

| Server | Tool | Arguments |
|---|---|---|
| pos_esl_mcp | `set_price` | `SetPriceIn {batch_id, price}` |
| pos_esl_mcp | `publish_bundle` | `PublishBundleIn {batch_id, price, bundle_price?, items}` |
| pos_esl_mcp | `revoke` | `ShelfRevokeIn {batch_id, price?}` (label to put back) |
| outreach_mcp | `send_push` | `SendPushIn {batch_id, proposal_id, price, segment?, text}` |
| outreach_mcp | `send_whatsapp` | `SendWhatsAppIn {batch_id, proposal_id, price, partner_id?, text}` |
| outreach_mcp | `revoke` | `OutreachRevokeIn {batch_id, proposal_id, channel: offer\|b2b}` |
| outreach_mcp | `receive_reply` | `CafeReplyIn {thread_id, batch_id, text}` → Prompt Shields → `b2b.reply.received` |

outreach_mcp also takes `POST /replies` with a `CafeReplyIn` body (202 with the `ToolResult`).

## auth (B, :8001, stretch)
`GET /auth/login`, `GET /auth/callback`, `GET /.well-known/jwks.json`.
`POST /auth/signup` takes `kind: staff|customer|business`. nginx asks `GET /auth/verify` for dashboard requests (staff only)
and `GET /auth/verify-shop` for storefront requests; both answer with `X-User-Email`, `X-User-Role` and `X-User-Id`.

## storefront (B, :8011)
Every request carries the `X-User-*` headers from nginx. `/shop` is for customers, `/business` for businesses, `/manage` for staff.

| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/shop/catalogue` | – | products with today's price, units and top picks |
| POST | `/shop/add-on` | `{lines: [{sku, units}], prefer?}` | one low-price extra `{sku, name, category, price, usual_price, goes_with}`, or null |
| POST, GET | `/shop/orders` | `{id, lines: [{sku, units, price}], add_on?: {sku, price}}` | the order (201); my orders |
| GET | `/business/requirements` | – | kinds of business and the papers each may send |
| POST, GET | `/business/profile` | multipart form with two files | the registration (201), or null |
| GET | `/business/window` | – | `{slot, closes_at, next_slot, next_opens_at, is_demo}` |
| GET | `/business/catalogue` | – | packs with price and packs left (approved, window open) |
| POST, GET | `/business/orders` | `{id, lines: [{sku, packs, pack_price, deal_id?}]}` | the order (201); my orders |
| POST, GET | `/business/deals` | `{sku, packs}` | a bargain (201, night only); tonight's bargains |
| POST | `/business/deals/{id}/offers` | `{price, text}` | the bargain with the negotiator's answer |
| POST | `/business/deals/{id}/accept` | – | the agreed bargain |
| GET | `/business/offers` | – | the B2B agent's offers to this business tonight, as bargains (night only, D70) |
| GET | `/manage/businesses`, `/manage/documents/{id}` | – | registrations with the agent's checks; one document (manager) |
| POST | `/manage/businesses/{id}/decision` | `{approve, note}` | the registration (manager) |
| PUT | `/manage/window` | `{slot: morning\|night\|null}` | the window (manager) |
| GET | `/manage/orders` | – | every web order |
| POST | `/manage/orders/{id}/collected` | – | the order (manager) |
| GET | `/manage/agent-deals` | – | `{summary: {offers, taken, bargained, no_deal, ignored, open, recovered, average_discount?}, offers: [{id, business, business_type, sku, name, category, packs, pack_price, price, discount, rounds, outcome, ordered, recovered, slot_id, created_at}]}`: the B2B agent's offers and what became of them (manager or viewer, D72) |

## agents (C, :8201 pricing, :8202 bundle, :8203 loyalty, :8204 b2b)
`POST /a2a/tasks` `AgentTask` → `Proposal`, or **204** when there is nothing to propose. Answer within 20 s.

`AgentTask.stock` lists every SKU except the at-risk one, including those with 0 units. The at-risk item and its units
are in `AgentTask.batch`, so a kit takes that item from `batch` and the rest from `stock`.

b2b_agent also serves `GET /safety` → `{prompt_shields: "on"|"off"}`: whether café text is screened (D64), and
`POST /bargain/turn` (internal, for storefront) `{sku, name, category, packs, packs_left, pack_size, opening_price, asking,
offer, round, hours_left, buyer_text, history}` → `{give_way, angle, reason, decided_by, screened, lessons_used}`: how far
the store gives way on a business's offer (D69). No store limit is sent. And `POST /offers/pick` (internal, for
storefront) `{business_type, past_skus, items: [{sku, name, category, hours_left, packs_left, pack_size}]}` →
`{picks: [{sku, packs, give_way (0–0.6), pitch}], decided_by, lessons_used}`: what to offer one business tonight (D70;
the share has a floor by hours left, D72).

## memory (C, :8005)
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/lessons` | `LessonCreate` | `LessonView` (201) |
| GET | `/lessons?status=` | – | `list[LessonView]` |
| GET | `/lessons/search?situation=&k=5&category=` | – | `list[LessonView]` (active or pinned only, pinned first) |
| PATCH | `/lessons/{id}` | `LessonPatch {status: pinned\|retired\|active}` (manager kill-switch) | `LessonView` |
| POST | `/lessons/{id}/feedback` | `FeedbackIn {success}` | `LessonView` |
| GET | `/posteriors?keys=a&keys=b` | – | `{key: Beta}` (unknown keys omitted) |
| PUT | `/posteriors` | `{key: Beta}` | `{key: Beta}` |
| POST | `/admin/reset` | – (only when `ENV=dev`) | `Ack` |

## learning (C, :8006)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/curve` | – | `list[CurvePoint {sim_day, regret_on?, regret_off?}]` |
| POST | `/mode` | `ModeIn {learning}` | `ModeIn` |
| POST | `/nightly/{sim_day}` | – | `NightlyResult {sim_day, status: done\|skipped}` |
| GET | `/postmortems/{sim_day}?learning=` | – | `PostMortem {sim_day, learning_on, regret_on?, regret_off?, batches, critic?, worst_batches, lessons}` (D58) |
| GET | `/runs` | – | `list[LearningRun {learning_on, first_day, last_day, days, total_regret, mean_regret}]` (D58) |
| GET | `/outcomes?sim_day=&learning=true` | – | `list[OutcomeView {learning_on, sim_day, batch_id, category, revenue, units_sold, units_wasted, actions}]`: the batches that finished that day, as recorded (D67) |
| POST | `/whatif/parse` | `WhatIfQuestion {question}` (1 to 500 characters) | `WhatIfParse {out_of_scope, message?, reason?, preset?: {preset, sim_day}, scenario?: {sim_day, batch_id \| category, hour, action, discount}}`; 503 when Azure OpenAI is not configured, 502 when the model fails (D67) |
| GET | `/about` | – | `LearningAbout {seed, recorded_at?}`: what the curve was recorded from (D65) |
| POST | `/offers/learn/{sim_day}` | – | `{offers, created, merged}`: lessons from the B2B agent's offers now, as the nightly job writes them (internal, demo; 409 when learning is off, D72) |
| GET | `/reports/daily?from=&to=` | – | `list[DailyReport]` per day and learning mode: revenue, cost, margin, markdown spend, waste, recovered vs no markdown (D66); money from whole-life sales, `full_sales` (D68) |
