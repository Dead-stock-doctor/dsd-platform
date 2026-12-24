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
| GET | `/loyalty/segments` | – | `{segment: {size, response_rate, affinity: [category]}}` (D46) |
| GET | `/partners` | – | `{partner_id: {name, buys: [category], max_qty}}` (D46) |

## inventory (A, :8002)
| Method | Path | Request | Response |
|---|---|---|---|
| GET | `/stock` | – | `list[StockItem]` |
| GET | `/batches?at_risk=bool` | – | `list[BatchRecord]` (Batch + `status`) |
| GET | `/batches/{batch_id}` | – | `BatchRecord` |
| POST | `/sales` | `SaleIn {batch_id, units, price, channel, sim_day, sim_hour}` | `Ack` (201) |
| GET | `/proposals?status=pending\|approved\|overridden\|auto` | – | `list[ProposalView]` |
| POST | `/proposals` | `ProposalCreate` (every decision; `status="auto"` updates `batch.price` at once) | `ProposalView` (201) |
| POST | `/proposals/{id}/approve` | `ApproveIn {price?}` + header `X-User-Email` | `ProposalView` |

`ProposalView` = `ProposalCreate` + `sku, current_price, list_price, floor_price, status, created_at`.

## orchestrator (B, :8010)
| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/runs` | `RunCreate {batch_id}` | `RunView {run_id, status, proposals, decision}` (201) |
| GET | `/runs/{run_id}` | – | `RunView` |

## domain_mcp (B, :8101) — MCP tools, not HTTP
`get_at_risk_batches`, `get_stock`, `get_day_context`, `get_lessons`, `get_posteriors`.

## auth (B, :8001, stretch)
`GET /auth/login`, `GET /auth/callback`, `GET /.well-known/jwks.json`.

## agents (C, :8201 pricing, :8202 bundle, :8203 loyalty, :8204 b2b)
`POST /a2a/tasks` `AgentTask` → `Proposal`, or **204** when there is nothing to propose. Answer within 20 s.

`AgentTask.stock` lists every SKU except the at-risk one, including those with 0 units. The at-risk item and its units
are in `AgentTask.batch`, so a kit takes that item from `batch` and the rest from `stock`.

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
