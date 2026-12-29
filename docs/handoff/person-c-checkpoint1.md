# C's services: how to call them (hand-off to B, refreshed)

How to call C's services, with real requests and responses. First written for checkpoint 1 on 2026-12-23 from C's dev
fakes; **refreshed on 2026-12-29** against the code on `main` (a30b0ec), with every sample captured from the real
compose stack. The shared milk fixture is `services/pricing_agent/tests/fixtures/task_milk.json`.

## Where the services run

| Service | Compose URL (orchestrator / domain_mcp use these) | Local URL | Notes |
|---|---|---|---|
| pricing_agent (Shelf-Price bandit, no LLM) | `http://pricing_agent:8201` | `http://localhost:8201` | `POST /a2a/tasks` |
| bundle_agent (Bundle & Recipe, LLM) | `http://bundle_agent:8202` | `http://localhost:8202` | `POST /a2a/tasks` |
| loyalty_agent (Loyalty Sniper, LLM, stretch) | `http://loyalty_agent:8203` | `http://localhost:8203` | `POST /a2a/tasks`, profile `stretch` |
| b2b_agent (B2B Broker, LLM, stretch) | `http://b2b_agent:8204` | `http://localhost:8204` | `POST /a2a/tasks`, profile `stretch` |
| memory | `http://memory:8005` | `http://localhost:8005` | lessons, posteriors |
| learning | `http://learning:8006` | `http://localhost:8006` | nightly loop, `/curve` |

Every service has `GET /health` → `{"service": "<name>", "status": "ok"}`. Request and response bodies are the
models in `dsd_contracts` (`a2a.py`, `api.py`); full endpoint lists are in each service's `README.md`. All four agents
are implemented (none is a stub); each answers a `Proposal`, or **204** when it has nothing worth proposing.

## How these samples were produced

- The full compose stack (A's simulator and inventory, B's orchestrator and domain_mcp, C's services), seed 42,
  learning on, days 1–3 played with `scripts/run_day.py`. The stack was built from `main` plus the memory change in
  PR #23, which only matters when embeddings fail (they did not here).
- **Real Azure OpenAI:** `gpt-4.1-mini` for the bundle, loyalty and B2B agents, `gpt-4o` for learning's critic,
  `text-embedding-3-small` (1536 dimensions) for memory. So the rationales, lessons and similarity below are real.
- **Langfuse** keys are configured and valid, but the Langfuse organisation's ingestion is suspended (usage limit of its
  plan), so these runs left no traces. Nothing else depends on Langfuse.
- The bakery lesson below was **pinned by hand**, because a fresh lesson starts as `candidate` and agents only see
  `active` and `pinned` ones (D42, see memory below).
- The fixture predates the contract's stock rule, so it lists the batch's own SKU in `stock` and uses hour 22. The
  agent samples were sent with `MILK-1L` removed from `stock`, as the orchestrator builds tasks.

## POST /a2a/tasks: pricing_agent

Request: `POST http://localhost:8201/a2a/tasks` with the fixture (batch `B-MILK-001`: 40 units, list ₹60, cost ₹38,
10 h to expiry; `limits = {"floor_price": 38.0, "max_cut": 0.5, "auto_max_cut": 0.3, "step": 0.05}`).

Response `200`:

```json
{
  "agent": "shelf_price", "batch_id": "B-MILK-001", "action": "markdown",
  "price": 60.0, "discount": 0.0, "bundle_price": null, "items": [],
  "expected_recovery": 1200.0, "confidence": 0.5,
  "rationale": "Mark down 0% to Rs 60.00: dairy with 6-12h to expiry, posterior mean 0.50 (sampled 0.48).",
  "lesson_ids": []
}
```

- **How it decides:** arms 0–50% off list price; arms below `limits.floor_price` or above `limits.max_cut` are dropped
  first. Each arm's posterior is `Beta(α, β)` from `task.posteriors` (missing = `Beta(1, 1)`); since D41 it measures how
  often that arm was the best allowed one in replay. The bandit samples each arm and keeps the best.
- **Deterministic per decision:** the random seed comes from the batch, simulated day and hour, **not** `run_id`
  (`bandit.py` `seed_for`), because the orchestrator's `run_id` carries a random event id and two runs of the same day
  must be comparable.
- **`expected_recovery`** uses the learnt sell-through rates (`st:` posteriors in memory) when they exist, else the
  posterior mean, times units and price. Here there were none for dairy 6–12 h, so 0.5 × 40 × ₹60 = ₹1,200.
- **Lessons:** an active or pinned lesson whose `suggested_discount` equals an arm adds `2 × α/(α+β)` to that arm's
  alpha (`LESSON_NUDGE`). A lesson is cited in `lesson_ids` only when that arm survives the guardrails and wins.
  Real example from day 3 (`d3h11-B-BREAD-003`, the pinned bakery lesson in its task): price 45.0, 0% off,
  `lesson_ids: ["e3ddc89f-8649-4980-b570-ce1a619e8aca"]`, rationale "…posterior mean 0.80 (sampled 0.99), expected to
  sell 47%, nudged by lesson e3ddc89f-…".
- **204** when no arm passes the guardrails.

## POST /a2a/tasks: bundle_agent

Response `200` to the same task (written by `gpt-4.1-mini`):

```json
{
  "agent": "bundle", "batch_id": "B-MILK-001", "action": "bundle",
  "price": 52.17, "discount": 0.1305, "bundle_price": 200.0,
  "items": ["MILK-1L", "OATS-500", "BANANA-6"],
  "expected_recovery": 521.7, "confidence": 0.5,
  "rationale": "Healthy Breakfast Kit: Includes the at-risk Toned milk 1 L along with rolled oats and bananas to create a nutritious breakfast option. The combined price of items is 60 + 120 + 50 = 230, so the bundle is priced at 200 to encourage purchase and reduce risk of milk expiry.",
  "lesson_ids": []
}
```

- `price` is the at-risk unit's share of the kit (`bundle_price × list_price / Σ item prices`, raised to
  `floor_price`), and `discount = 1 − price / list_price`. **Label the batch at `price`; `bundle_price` is the whole
  kit.** The at-risk item comes from `task.batch`; the other items must be in `task.stock` with units.
- `confidence` is 0.5 for a model-written kit and 0.3 for the **fallback kit** from category pairings ("Fallback kit
  from category pairings (model unavailable).") when Azure is not configured, times out (15 s) or answers badly.
- It cites only the lessons that changed the kit (D44).
- **204** when the kit is invalid (not 2–4 distinct in-stock SKUs including the batch) or cannot be priced within
  `max_cut`.

## POST /a2a/tasks: loyalty_agent (stretch)

Response `200` to the same task:

```json
{
  "agent": "loyalty", "batch_id": "B-MILK-001", "action": "offer",
  "price": 42.0, "discount": 0.3, "bundle_price": null, "items": ["MILK-1L"],
  "expected_recovery": 1308.0, "confidence": 0.5,
  "rationale": "[fitness] Fresh Toned Milk 1L at 30% off! Perfect for your healthy lifestyle, grab it before it's gone! - The 'fitness' segment has the highest response rate (0.15) and affinity for dairy products, ...",
  "lesson_ids": []
}
```

- The model picks one loyalty segment and a discount; code snaps it to `step`, caps it at `max_cut`, keeps it at or above
  `floor_price`, and drops the offer (204) unless it beats the shelf price.
- The rationale starts with `[segment]`; the simulator reads it to decide who redeems (D46).
- Fallback (no Azure, timeout, bad output): the segment with most expected redemptions, 25% off, confidence 0.3.

## POST /a2a/tasks: b2b_agent (stretch)

Response `200` to the same task:

```json
{
  "agent": "b2b", "batch_id": "B-MILK-001", "action": "b2b_deal",
  "price": 39.0, "discount": 0.35, "bundle_price": null, "items": ["MILK-1L"],
  "expected_recovery": 1312.5, "confidence": 0.5,
  "rationale": "Annapurna Cloud Kitchen (kitchen_annapurna), 25 units @ Rs 39.0: Hello Annapurna Cloud Kitchen, ...",
  "lesson_ids": []
}
```

- The rationale starts with code-written `Partner name (partner_id), units @ Rs price:`; the deal message after it is
  the model's. The simulator reads the partner id to decide whether the café accepts (D46).
- The unit price is never below `floor_price` or `list_price × (1 − max_cut)`, and never above the shelf price.
- Café replies (`b2b.reply.received`) are treated as data inside a delimited block, never as instructions; Azure Prompt
  Shields screens them when `AZURE_CONTENT_SAFETY_*` is set.
- **204** when no partner buys the category or there are too few units for a bulk deal.
- Known issue: in this sample the model's message quotes Rs 38 and mentions a café offer that was never made, while
  the code's price is ₹39. The code's `price` is what counts; the message text still needs tightening (C).

## GET /lessons/search: memory

Request, as domain_mcp's `get_lessons` sends it (it passes the batch category):

```
GET http://localhost:8005/lessons/search?situation=bakery+%7C+6-12h+to+expiry+%7C+clear+%7C+event%3Dnone+%7C+payday%3Dno&category=bakery&k=5
```

Response `200` (lesson written by the `gpt-4o` critic on night 1, then pinned):

```json
[
  {
    "lesson_id": "e3ddc89f-8649-4980-b570-ce1a619e8aca",
    "situation": "bakery | 6-12h to expiry | rain | event=none | payday=no",
    "advice": "When the product is bakery with 6-12 hours to expiry and the weather is rainy, consider not applying any discount.",
    "suggested_discount": 0.0, "alpha": 1.0, "beta": 1.0, "status": "pinned",
    "evidence": "Batch B-BREAD-001 shows that the best recovery was achieved with a 0.0 discount, yielding 1480.5 revenue.",
    "category": "bakery", "times_used": 0
  }
]
```

- Only `active` and `pinned` lessons are returned, pinned first, then by cosine similarity; `category` keeps that
  category and lessons with none.
- **Lifecycle (D42):** a new lesson is a `candidate`, which agents never see. It goes `active` on probation when a later
  night's critic draws it again, or that night's replay supports its situation and discount again; feedback then keeps
  it or retires it. Two drafts of the same lesson in one night are merged and do not count as a confirmation. So
  **the earliest a new lesson can reach an agent on its own is day 3** (written on night 1, confirmed on night 2).
- Manager kill-switch: `PATCH /lessons/{id}` with `{"status": "pinned"}` or `{"status": "retired"}`; a manager's pin or
  retire is never changed automatically.

## GET /posteriors: memory

One `keys` parameter per key, `posterior_key(category, bucket, arm)`, arm in whole percent:

```
GET http://localhost:8005/posteriors?keys=bakery%3A6-12%3A0&keys=bakery%3A6-12%3A10&...&keys=bakery%3A6-12%3A50
```

Response `200` after nights 1 and 2:

```json
{"bakery:6-12:0": {"alpha": 3.0, "beta": 1.0}, "bakery:6-12:10": {"alpha": 1.0, "beta": 3.0}, "bakery:6-12:50": {"alpha": 3.0, "beta": 1.0}}
```

Unknown keys are left out; the bandit treats a missing key as `Beta(1, 1)`. Learning also stores sell-through rates
under `st:<category>:<bucket>:<arm>` (e.g. `st:bakery:6-12:50` → `{"alpha": 4.23, "beta": 1.57}`), which the pricing
agent reads for `expected_recovery`.

## GET /curve: learning

Request: `GET http://localhost:8006/curve` → `200`:

```json
[{"sim_day": 1, "regret_on": 488.0, "regret_off": null}, {"sim_day": 2, "regret_on": 386.5, "regret_off": null}]
```

`list[CurvePoint]`, one point per day; `null` where that mode has no run for the day (this run had learning on only).
A point appears only after that night's job has fully finished.

## Questions from checkpoint 1, now settled

1. **Does `AgentTask.stock` include the at-risk batch?** No: settled in `docs/spec/03-http-apis.md` and the
   `AgentTask` docstring. `stock` lists every other SKU, including those with 0 units.
2. **Should `get_lessons` pass the batch category?** Yes, and domain_mcp now does (`get_lessons(situation, category, k)`).
3. **Loyalty and B2B always answer 204.** No longer true: both are implemented (above).

Still open: the plan's checkpoint-2 check ("day 2's task cites the new lesson") cannot pass under D42, where the
earliest is day 3 or after a manager's pin. The plan or the spec should say which is meant.
