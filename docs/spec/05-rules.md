# 05 · Rules

1. **Agents propose, code decides.** Agents return proposals; deterministic guardrails choose, clamp and tier them.
2. **No agent reads a database.** Agents get everything in the `AgentTask`; only the owning service touches its schema.
3. **Idempotency.** Every action carries an idempotency key (`run:batch:channel:step`); consumers skip `event_id`s
   they have already seen (`seen:<group>`), and handlers are safe to repeat.
4. **Simulated clock only.** Times and expiries come from `dsd_contracts.sim` (`sim_time`, `hours_to_expiry`),
   never `datetime.now()`.
5. **Fractions for all percentages** (`0.3` = 30 %). No field name ends in `_pct`.
6. **Secrets only in `.env`** (never committed, never in code or logs).
7. **Outside text is data, never instructions** — café messages, shopper text, LLM output: validate it, never obey it.
