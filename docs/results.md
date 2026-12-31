# Multi-seed check: does learning lower regret? (2026-12-31)

**Question.** Across seeds, how much lower is the average regret on days 6–10 with learning **on** than with it
**off**? Regret per batch = recovery of the best fixed discount minus actual recovery, in rupees (lower is better;
`docs/spec/04-algorithms.md`).

**How it was run.** For each seed 1–5: an empty stack (`docker compose down -v`, then up, profile `stretch`, real
Azure OpenAI models), then `scripts/experiment.py --days 10 --seed N`: 10 days learning off, full reset (store,
orchestrator, memory), the same 10 days learning on, manager approving every proposal as proposed. Code: the
v1.1.0 split repos at main 2026-12-31, unchanged for this check (nothing was tuned). Wall clock 15:07–17:42 IST.
Raw curves: `docs/results/curve-s<N>.json`; per day: `docs/results/multiseed_daily.csv`; per seed:
`docs/results/multiseed.csv` (with seed 42: `multiseed_with_seed42.csv`).

## Days 6–10, five fresh seeds

| Seed | Days 6-10 regret, learning off (Rs) | Learning on (Rs) | Drop (Rs) | Drop | Days 1-5 drop (noise + first nights) |
|---|---|---|---|---|---|
| 1 | 429.85 | 292.75 | 137.10 | +31.9% | +38.3% |
| 2 | 489.65 | 489.10 | 0.55 | +0.1% | +30.4% |
| 3 | 381.57 | 387.69 | -6.12 | -1.6% | +11.2% |
| 4 | 491.25 | 345.25 | 146.00 | +29.7% | +24.1% |
| 5 | 303.90 | 295.85 | 8.05 | +2.6% | +33.1% |
| **mean** | 419.24 | 362.13 | 57.12 | **+12.6%** | +27.4% |

"Drop" is (off − on) / off: positive means learning on had lower regret.

| Five seeds (1–5) | Value |
|---|---|
| Mean drop | **12.6%** (₹57.12 a day) |
| Range | **−1.6% to +31.9%** (₹−6.12 to ₹146.00 a day) |
| Seeds where learning was better | 4 of 5 (two of them by less than 3%) |
| Standard deviation across seeds | 16.7 points (standard error of the mean ≈ 7.5 points) |

## With seed 42 (the recorded demo run)

Seed 42's demo snapshot (`demo/snapshot-seed42/results/curve_demo.json`, recorded 2026-12-30 on the code of that day,
before the split) gives days 6–10: **₹465.00 off, ₹246.80 on, a 46.9% drop.**

| Six runs (seeds 1–5 + 42) | Value |
|---|---|
| Mean drop | **18.3%** (₹83.96 a day) |
| Range | **−1.6% to +46.9%** |
| Runs where learning was better | 5 of 6 |

Two earlier seed-42 runs on older code (2026-12-29, `results/curve_10.json` and `curve_30.json`) gave 29.2% (10-day)
and 39.0% (30-day run, days 6–10).

## How to read this (honestly)

- **Learning lowered regret on average, but the effect is uneven and not proven.** The five-seed mean (12.6%) is
  about 1.7 standard errors from zero. Two seeds (2 and 5) show almost no effect and seed 3 is slightly worse.
- **The seed-42 demo run is the best case**, not the typical one. Quote it as "one recorded run" and quote the
  multi-seed mean and range next to it.
- **Run-to-run noise is large.** On day 1, before learning has done anything, the two halves of the same seed already
  differ a lot (seed 3: ₹345.75 off vs ₹93.75 on; seed 5: ₹265.50 off vs ₹483.00 on), because the LLM agents and
  the shoppers do not repeat exactly. The days 1–5 column above mixes that noise with the first nights of learning.
- Everything here is a **simulation** (a seeded store, simulated shoppers and businesses), not a real shop.
- Not done: more seeds (each takes about 30 minutes and model calls), and a run with the agents' model calls fixed to
  reduce the noise.
