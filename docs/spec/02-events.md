# 02 · Events

Source: `contracts/dsd_contracts/events.py` · JSON Schemas: [`schemas/`](schemas/) (`Event.json` and one per payload).

**Transport:** Redis Streams, one stream per type named `dsd.<type>`, one consumer group per consuming service.
Each entry has a single field `event` holding the envelope JSON (`to_stream` / `from_stream`). Consumers skip
`event_id`s already in the Redis set `seen:<group>`.

**Envelope** `Event`: `event_id` (UUID), `type`, `idempotency_key` (`run:batch:channel:step`), `occurred_at`
(wall clock), `schema_version` (`"1.0"`), `payload`. Build with `make_event(type, payload_model, key)`, which
rejects a payload of the wrong type; read with `payload_of(event)`.

**Idempotency keys** (D51): `idempotency_key(run, subject, channel, step)` → `run:subject:channel:step`. Events of a
simulated day that no run started use `day_key(sim_day, subject, channel, step)` → `day-<N>:…`; sales and checkpoints
end in an hour (`day-3:<batch>:shelf:10` hour of the day, `day-3:<batch>:offer:<proposal>:58` hour since day 1), and
`parse_day_key(key)` returns `(sim_day, hour of the day)`. Read keys with these helpers, never by splitting them.

| Event | Publisher | Consumers | Payload fields |
|---|---|---|---|
| `checkpoint.due` | Watchdog (A) | orchestrator (B) | `store_id, sim_day, sim_hour, batch_ids, at_risk_units` |
| `price.proposed` | orchestrator (B) | inventory (A) | `proposal_id, run_id, batch_id, price, discount, tier="manager", rationale, lesson_ids, agent?` |
| `price.approved` | inventory (A) | orchestrator (B) | `proposal_id, batch_id, price, approved_by, override` |
| `sale.completed` | inventory (A) | orchestrator (B) | `batch_id, units, price, channel` (shelf/bundle/offer/b2b) |
| `b2b.reply.received` | simulator cafés (A, stretch) | b2b_agent (C, stretch); orchestrator (B, stretch) | `thread_id, batch_id, text, verdict="clean"` |
| `day.closed` | Watchdog (A) | learning (C) | `store_id, sim_day` |
| `outcome.recorded` | inventory (A) | learning (C) | `batch_id, sim_day, revenue, units_sold, units_wasted, actions: [ActionRecord], total_revenue?, total_units_sold?` (revenue/units_sold: the last day; total_*: the batch's whole life, D68) |

`ActionRecord`: `proposal_id, run_id, agent, action, tier (auto|manager), discount, price, lesson_ids,
approved_by, category, sim_hour, hours_to_expiry` — `category` and `hours_to_expiry` let learning rebuild the
posterior key of each action.

Discounts are fractions (`0.3` = 30 %).
