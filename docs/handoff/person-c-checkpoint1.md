# Checkpoint 1 hand-off: Person C → Person B

How to call C's services, with real requests and responses captured on 2026-12-23 from the running services
(`person-c` branch), using the shared milk fixture `services/pricing_agent/tests/fixtures/task_milk.json`.

## Where the services run

| Service | Compose URL (orchestrator / domain_mcp use these) | Local URL | Owner notes |
|---|---|---|---|
| pricing_agent (Shelf-Price bandit, no LLM) | `http://pricing_agent:8201` | `http://localhost:8201` | `POST /a2a/tasks` |
| bundle_agent (Bundle & Recipe, LLM) | `http://bundle_agent:8202` | `http://localhost:8202` | `POST /a2a/tasks` |
| memory | `http://memory:8005` | `http://localhost:8005` | lessons, posteriors |
| learning | `http://learning:8006` | `http://localhost:8006` | nightly loop, `/curve` |
| loyalty_agent, b2b_agent (stretch) | `http://loyalty_agent:8203`, `http://b2b_agent:8204` | | stubs: always **204** for now |

Every service has `GET /health` → `{"service": "<name>", "status": "ok"}`. Request and response bodies are the
models in `dsd_contracts` (`a2a.py`, `api.py`); full endpoint lists are in each service's `README.md`.

## How these samples were produced, and what is fake

Captured locally against a dev Postgres (pgvector) and Redis, not the full compose stack:

- **Simulator and inventory were C's dev fake** (`services/learning/devtools/fake_sim.py`), not A's services.
  Day 1 was played with `devtools/fake_day.py --day 1 --seed 42`, and learning's nightly job then wrote the
  lessons, posteriors and curve point you see below. So **the lessons, posteriors and regret numbers come
  from dev fakes**; the shapes are real.
- **No Azure OpenAI keys were set**, so:
  - bundle_agent answered with its **canned fallback kit** (`confidence: 0.3`). With Azure set, the same
    shape comes back with `confidence: 0.5` and a model-written rationale.
  - memory used its **hashing embedding** (dev only) instead of `text-embedding-3-small`, so search ranks
    similarity crudely.
  - learning's critic was the **rule-based fallback** (`"critic": "rules"`) instead of GPT-4o.
- pricing_agent has no fakes: it is deterministic for a given `run_id`, so the same task always gives the
  same proposal.
- One lesson was **pinned by hand** (the manager kill-switch below), because fresh lessons start as
  `candidate` and search only returns `active` or `pinned` ones.

## POST /a2a/tasks — pricing_agent

Request: `POST http://localhost:8201/a2a/tasks`, body = the fixture as-is:

```json
{
  "run_id": "run-demo-0001",
  "batch": {
    "batch_id": "B-MILK-001", "sku": "MILK-1L", "name": "Toned milk 1 L", "category": "dairy",
    "units": 40, "unit_cost": 38.0, "list_price": 60.0, "price": 60.0, "floor_price": 30.0,
    "expires_at": "2026-01-02T08:00:00Z", "hours_to_expiry": 10.0
  },
  "stock": [
    {"sku": "MILK-1L", "name": "Toned milk 1 L", "category": "dairy", "units": 40, "price": 60.0},
    {"sku": "CURD-400", "name": "Curd 400 g", "category": "dairy", "units": 22, "price": 45.0},
    {"sku": "BREAD-WHT", "name": "White bread 400 g", "category": "bakery", "units": 25, "price": 45.0},
    {"sku": "BUNS-6", "name": "Pav buns (6)", "category": "bakery", "units": 14, "price": 35.0},
    {"sku": "OATS-500", "name": "Rolled oats 500 g", "category": "pantry", "units": 18, "price": 120.0},
    {"sku": "COCOA-100", "name": "Cocoa powder 100 g", "category": "pantry", "units": 0, "price": 90.0},
    {"sku": "BANANA-6", "name": "Bananas (6)", "category": "produce", "units": 30, "price": 50.0},
    {"sku": "SPINACH", "name": "Spinach bunch", "category": "produce", "units": 12, "price": 30.0}
  ],
  "context": {"sim_day": 1, "hour": 22, "weather": "clear", "event": null, "is_payday": false},
  "lessons": [],
  "posteriors": {},
  "limits": {"floor_price": 38.0, "max_cut": 0.5, "auto_max_cut": 0.3, "step": 0.05}
}
```

Response `200`:

```json
{
  "agent": "shelf_price", "batch_id": "B-MILK-001", "action": "markdown",
  "price": 48.0, "discount": 0.2, "bundle_price": null, "items": [],
  "expected_recovery": 960.0, "confidence": 0.5,
  "rationale": "Mark down 20% to Rs 48.00: dairy with 6-12h to expiry, posterior mean sell-through 0.50 (sampled 0.79).",
  "lesson_ids": []
}
```

**204** means no arm passes the guardrails (every discounted price is below `floor_price` or above `max_cut`).

### Same agent, task built the way your orchestrator builds it

The same fixture with three changes, as `McpContextLoader` builds it: the batch's SKU (`MILK-1L`) left out of
`stock`; `lessons` from `GET /lessons/search` (below); `posteriors` from `GET /posteriors` (below):

```json
"lessons": [{"lesson_id": "56649b6e-5962-49fa-a6c0-68656e00871c",
             "situation": "dairy | 6-12h to expiry | cloudy | event=none | payday=yes",
             "advice": "When a dairy batch has 6-12h to expiry, mark it down 40%.",
             "suggested_discount": 0.4, "alpha": 1.0, "beta": 1.0, "status": "pinned"}],
"posteriors": {"dairy:6-12:10": {"alpha": 3.4285714285714284, "beta": 3.571428571428571}}
```

Response `200`: identical to the one above (20% off, ₹48, `lesson_ids: []`). The lesson is **not** cited, and
that is correct: it suggests 40% off, and 60 × 0.6 = ₹36 is below the ₹38 floor, so the 40% arm is dropped
before any lesson can nudge it. A lesson is cited only when its `suggested_discount` is an arm that survives
the guardrails and that arm wins.

## POST /a2a/tasks — bundle_agent

Request: `POST http://localhost:8202/a2a/tasks`, same fixture body as above.

Response `200` (**fallback kit, Azure not configured**):

```json
{
  "agent": "bundle", "batch_id": "B-MILK-001", "action": "bundle",
  "price": 51.0, "discount": 0.15, "bundle_price": 191.25,
  "items": ["MILK-1L", "BREAD-WHT", "OATS-500"],
  "expected_recovery": 510.0, "confidence": 0.3,
  "rationale": "Fallback kit from category pairings (model unavailable).",
  "lesson_ids": []
}
```

- `price` is the at-risk unit's share of the kit (`bundle_price × list_price / Σ item prices`, raised to
  `floor_price`), and `discount = 1 − price / list_price`. **Label the batch at `price`; `bundle_price` is the
  whole kit.**
- The orchestrator-shaped task (batch left out of `stock`) gives the same response. Before this commit the
  bundle agent required the batch SKU to be in `stock`, so with your orchestrator it would have answered **204
  every time**; it now takes the batch from `task.batch` (see question 1).
- **204** when the model's kit is invalid (not 2–4 distinct in-stock SKUs including the batch) or can't be
  priced within `max_cut`. The model call times out at 15 s, well inside your 20 s `agent_timeout_s`.

## GET /lessons/search — memory

The manager kill-switch used to make the sample lesson searchable:

`PATCH http://localhost:8005/lessons/56649b6e-5962-49fa-a6c0-68656e00871c` with `{"status": "pinned"}` →
`200`, the lesson below with `"status": "pinned"`. (`"retired"` hides it from search for good; a manager pin or
retire is never changed automatically.)

Request (the situation is `sim.situation_text(batch, context)` for the fixture, as your loader sends it):

```
GET http://localhost:8005/lessons/search?situation=dairy+%7C+6-12h+to+expiry+%7C+clear+%7C+event%3Dnone+%7C+payday%3Dno&k=5
```

Response `200` (**lesson written by the dev-fake day 1 and the rule-based critic**):

```json
[
  {
    "lesson_id": "56649b6e-5962-49fa-a6c0-68656e00871c",
    "situation": "dairy | 6-12h to expiry | cloudy | event=none | payday=yes",
    "advice": "When a dairy batch has 6-12h to expiry, mark it down 40%.",
    "suggested_discount": 0.4, "alpha": 1.0, "beta": 1.0, "status": "pinned",
    "evidence": "day 1 batch S42-D1-B11: 10% off earned Rs 918; 40% would have earned Rs 1080 (regret Rs 162).",
    "category": "dairy", "times_used": 0
  }
]
```

Only `active` and `pinned` lessons are returned, pinned first, then by cosine similarity. Optional
`&category=dairy` restricts results to that category (or to lessons with no category). The response is
`list[LessonView]`; `Lesson` in `AgentTask` is its subset (your loader already narrows it).

## GET /posteriors — memory

Request: one `keys` parameter per key (`posterior_key(category, bucket, arm)`, arm in whole percent):

```
GET http://localhost:8005/posteriors?keys=dairy%3A6-12%3A0&keys=dairy%3A6-12%3A10&keys=dairy%3A6-12%3A20&keys=dairy%3A6-12%3A30&keys=dairy%3A6-12%3A40&keys=dairy%3A6-12%3A50
```

Response `200` (**values from the dev-fake day 1**):

```json
{"dairy:6-12:10": {"alpha": 3.4285714285714284, "beta": 3.571428571428571}}
```

Unknown keys are left out; the bandit treats a missing key as `Beta(1, 1)`.

## GET /curve — learning

Request: `GET http://localhost:8006/curve`

Response `200` (**regret from the dev-fake day 1**, learning on; there was no learning-off run here):

```json
[{"sim_day": 1, "regret_on": 888.5, "regret_off": null}]
```

`list[CurvePoint]`, one point per day; `null` where that mode has no run for the day. This matches
`CurvePoint` in `web/src/api.ts`. A point appears only after that night's job has fully finished.

## Questions for B

1. **Does `AgentTask.stock` include the at-risk batch?** Your `McpContextLoader` leaves it out; the fixture
   (and the spec's silence) has it in. C's agents now accept both, so nothing breaks either way, but please
   state the rule in `docs/spec/03-http-apis.md` (or the `AgentTask` docstring) so the stretch agents and A's
   simulator assume the same thing.
2. **Should `get_lessons` pass the batch category?** memory's search takes `&category=`, but domain_mcp's
   `get_lessons` sends only `situation` and `k`. Without it, a lesson from another category can rank in the
   top 5 when the embedding is close (more likely with dev hashing embeddings). Suggest adding a `category`
   argument and passing `batch.category`.
3. **Loyalty and B2B agents always answer 204 until milestone 6.** Your orchestrator calls all four agents
   every checkpoint; that is fine, but expect `"no proposal"` outcomes for `loyalty` and `b2b` in the run
   record until then.
