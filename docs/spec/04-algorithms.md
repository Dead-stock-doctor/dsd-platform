# 04 · Algorithms

Every number here is a **starting value**; change it with a `06-decisions.md` entry. Percentages are fractions.

## Watchdog (A)
- `at_risk = units − velocity_per_hour × hours_to_expiry`, with `velocity_per_hour` the mean units sold over the
  last 3 sim-hours. A batch with `at_risk > 0` gets a `checkpoint.due`.
- No repeat checkpoint for the same batch within 2 sim-hours.

## Guardrails (B, in the orchestrator)
- `limits.floor_price` = `max(unit_cost, batch.floor_price)` until 6 sim-hours before expiry, then `batch.floor_price`.
- Clamp the proposed price between `limits.floor_price` and `list_price × (1 − max_cut)`: never below the floor,
  never a cut deeper than `max_cut` (0.5) off `list_price`. Round the discount to `step` (0.05); if the floor is
  above `list_price × (1 − max_cut)`, the floor wins.
- A kit contains the at-risk item and at least one other SKU, never costs more than its items, and cuts the other items
  by at most `max_cut`.
- **Auto tier** when all hold: `discount ≤ auto_max_cut` (0.3), for a kit also the cut on the whole kit, batch value (`units × price`) ≤ ₹5,000,
  `confidence ≥ 0.7`, and it is not the morning plan. Otherwise **manager** tier.

## Shelf-Price bandit (C)
- Arms `ARMS = (0, 0.1, 0.2, 0.3, 0.4, 0.5)`, discounts off `list_price`; arms outside the guardrails are dropped.
- Thompson sampling: for each arm sample `p ~ Beta(α, β)` from `posteriors[posterior_key(category, bucket, arm)]`
  (missing = Beta(1, 1)) and score `p × units × list_price × (1 − arm)`; highest wins. RNG seeded from
  batch, simulated day and hour.
- Lesson nudge: each lesson whose `suggested_discount` equals an arm adds `α += 2 × mean(lesson)` (`mean = α/(α+β)`).

## Learning (C)
- **Regret** = best replay recovery over all arms − actual revenue, per batch (`POST /replay` once per arm).
- **Critic** = GPT-4o on the top 3 regrets of the day → at most 3 conditional lessons with evidence.
- **Curator** merges a draft into an existing lesson when cosine similarity > 0.90 and both the situation
  and the `suggested_discount` are the same, else adds a candidate.
- **Lesson lifecycle:** candidate → active at mean > 0.6 after ≥ 3 uses, or on probation when a later night's
  critic or replay supports it again; active → retired at mean < 0.3;
  `pinned` and `retired` are set by a manager only and never change automatically. Feedback adds +1 to α or β.
- **Posteriors:** the allowed arm with the best replayed recovery gets `α += 5`; the arm used, if it is another one,
  gets `β += 5`. (`POSTERIOR_UPDATE=sell_through` restores `α += 5 × sold_ratio`, `β += 5 × (1 − sold_ratio)`.)
