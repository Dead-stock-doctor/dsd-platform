# Learning-curve results (D60)

Two runs of `scripts/experiment.py` on 2026-12-29 (UTC), each on its own freshly reset stack: N simulated days with
learning **off**, a full reset, then the same N days with learning **on**. The numbers come from learning's
`GET /curve` (`regret_on` / `regret_off` per day; lower is better). Regret per batch is recovery of the best fixed
discount arm minus actual recovery, in rupees (`docs/spec/04-algorithms.md`).

| | 10-day run | 30-day run |
|---|---|---|
| File | `curve_10.json` | `curve_30.json` |
| Seed | 42 (`SIM_SEED`, `--seed`) | 42 |
| Days | 10 off + 10 on | 30 off + 30 on |
| Wall clock (UTC) | 09:21:36 – 09:46:35 | 09:48:47 – 10:56 |

## Results

| Window | Run | Regret off (avg ₹/day) | Regret on (avg ₹/day) | Change | Days where on < off |
|---|---|---|---|---|---|
| Days 6–10 | 10-day | 488.00 | 345.65 | −29.2% | 4 of 5 |
| Days 6–10 | 30-day | 425.65 | 259.80 | −39.0% | 4 of 5 |
| Days 21–30 | 30-day | 634.30 | 447.32 | −29.5% | 7 of 10 |
| Days 1–10 | 10-day | 533.00 | 457.57 | −14.2% | 7 of 10 |
| Days 6–30 | 30-day | 530.28 | 380.18 | −28.3% | 17 of 25 |
| Days 1–30 | 30-day | 551.31 | 378.80 | −31.3% | 20 of 30 |

In both runs learning-on has lower regret. How sure is that? Read the caveats below first.

## What the code was

- Services (docker images `t1-*`) were built from commit `1d46332` on `track/reset-experiments` (based on main
  `a30b0ec`). That commit has the `seed.py --reset` fix that also empties the orchestrator, so no run inherits an
  earlier run's offers. In this PR the commit is rebased onto main `d0c1f67` as `e3c8fb7`. The code is the same; the
  rebase only adds the storefront work from #28, which these runs did not use.
- Host scripts: `scripts/experiment.py`, `run_day.py` and `seed.py` as in the next commit (`81de02b`, rebased as
  `1efad43`). It adds `experiment.py --out` and changes only comments in `seed.py`.
- Models (Azure OpenAI deployment names from settings):
  - `gpt-4.1-mini` for the bundle, loyalty and B2B agents. Bundle runs at `BUNDLE_TEMPERATURE=0`.
  - `gpt-4o` for learning's critic.
  - `text-embedding-3-small` for memory's lesson embeddings.
  - The pricing agent is the Thompson bandit, with no LLM.
- Stack: compose project `dsd-t1`, every service except auth, web and storefront, with the stretch profile
  (loyalty and B2B agents), `ENV=dev`.

## How it was run

```bash
# stack: docker compose -p dsd-t1 -f docker-compose.yml -f isolated.yml -f t1-images.yml --profile stretch up -d \
#   db redis simulator inventory watchdog orchestrator domain_mcp pricing_agent bundle_agent loyalty_agent \
#   b2b_agent memory learning          (isolated.yml: host ports 1xxxx, SIM_SEED=42, BUNDLE_TEMPERATURE=0)
export SIMULATOR_URL=http://localhost:18004 INVENTORY_URL=http://localhost:18002 LEARNING_URL=http://localhost:18006 \
  MEMORY_URL=http://localhost:18005 ORCHESTRATOR_URL=http://localhost:18010 SIM_SEED=42 \
  DATABASE_URL=postgresql+asyncpg://dsd:dsd@localhost:15434/dsd REDIS_URL=redis://localhost:16381/0 \
  EXPERIMENT_LEARNING_URL=http://localhost:18006 EXPERIMENT_MEMORY_URL=http://localhost:18005

uv run python scripts/seed.py --reset --reset-learning --days 30 --seed 42
uv run python scripts/experiment.py --days 10 --seed 42 --out results/curve_10.json -v

uv run python scripts/seed.py --reset --reset-learning --days 30 --seed 42
uv run python scripts/experiment.py --days 30 --seed 42 --out results/curve_30.json -v
```

`experiment.py` clears the curve once at the start (`POST /admin/reset` on learning). Before each half it runs
`seed.py --reset --days 30 --seed 42`, which empties the store, the simulator, the orchestrator and the event
streams, then calls memory's `POST /admin/reset` and sets learning's mode. Each day is
`run_day.py --day N --speed 6000 --manager approve [--no-learning]`. The learning-off half's regret survives the
reset because `--reset-learning` is not used between halves. The weather and event shown for each day were the same
in both halves of both runs. The seed delivers stock up to day 30 (the last batch arrives at hour index 704, day 30
08:00).

## Errors during the runs

Model errors were counted in the service logs for each run's time window. The patterns were `LLM failed`,
`critic LLM failed`, `embeddings failed`, `AuthenticationError` and HTTP 429 / `RateLimitError`, across the pricing,
bundle, loyalty and B2B agents, learning, memory, the orchestrator and domain_mcp.

| Run / half | LLM failed | critic LLM failed | embeddings failed | Auth errors | 429 | Critic mode |
|---|---|---|---|---|---|---|
| 10-day (both halves) | 0 | 0 | 0 | 0 | 0 | `llm` on all 10 learning-on nights |
| 30-day (both halves) | 0 | 0 | 0 | 0 | 0 | `llm` on all 30 learning-on nights |

Other problems, from the orchestrator's log (`memory unavailable, continuing without it` and agent failures). In
these cases the run went on without memory: no lessons and no posteriors for that decision.

| Run / half | Event | Runs affected |
|---|---|---|
| 10-day OFF | memory unavailable (ReadTimeout on `/lessons/search` and `/posteriors`, 7 lines) | d1h11 B-BERRIES-001, B-BREAD-001, B-SALAD-001 (start-up); d8h12 B-BUN-007 (RemoteProtocolError) |
| 10-day OFF | inventory `ReadError`, `load_context` retried and succeeded | d3h19 B-BERRIES-003 |
| 10-day **ON** | memory unavailable (RemoteProtocolError on `/posteriors`) | d9h12 B-CHICKEN-009: this decision ran without lessons or posteriors |
| 10-day **ON** | bundle agent `ReadError`, skipped for that run | d3h16 B-FISH-003 |
| 30-day OFF | memory unavailable (RemoteProtocolError on `/lessons/search`) | d15h17 B-BERRIES-015, d24h14 B-CAKE-021 |
| 30-day OFF | B2B agent `ReadError`, skipped for that run | d23h17 B-CURD-022 |
| 30-day ON | none | none |

In the off half, memory being unavailable matters little, because nothing has been learned yet. One decision in the
10-day learning-on half ran blind. The 30-day learning-on half was clean.

## Why learning wins here, from the data

- **Lessons were created and used.** In the 10-day run the critic wrote 25 lessons: 2 became active and lessons were
  used twice, with posterior feedback 1 success, 1 failure, 6 skipped. In the 30-day run it wrote 63 lessons: 10
  active, 3 retired and 50 candidates, used 86 times, with feedback 76 successes, 10 failures and 41 skipped. A
  longer run gives more lessons the chance to prove themselves. That fits the larger gain over days 1–30 than over
  days 1–10.
- **Most lessons say "don't discount yet".** 33 of the 63 lessons in the 30-day run suggest a discount of 0. The
  best fixed arm was 0 for most high-regret batches (meat and dairy with 12 or more hours left).
- **Where the gain comes from (30-day run, days 21–30).** Meat regret fell from ₹1949 to ₹837 and dairy from ₹1287
  to ₹640.5. Produce barely moved (₹2633 to ₹2521) and bakery not at all (₹436.5 to ₹438.8).
  - Biggest single gains: B-CHICKEN-025 on day 25 (₹494 to 0), B-PANEER-025 on day 28 (₹313.5 to 0) and
    B-SALAD-023 on day 23 (₹297 to 0).
  - Learning-on lost on some batches: B-SALAD-029 on day 29 (₹22.5 to ₹405), B-BERRIES-025 on day 26 and
    B-BANANA-025 on day 27, which were under-discounted near expiry. Produce with a short life is where the
    "don't discount" lessons go wrong.
  - In the 10-day run (days 6–10), the gain is spread across produce (₹799 to ₹445.5), dairy (₹546.8 to ₹356.2)
    and bakery (₹310.8 to ₹222.5). Meat moved less (₹783.5 to ₹704).
- **Days that drive the off average.** Days 20 (₹1711) and 28 (₹1636) in the 30-day off half. Learning-on halves
  them (₹744 and ₹883.5).

## Caveats (read before quoting)

- **One run per arm, so we cannot say how sure the result is.** The two learning-off halves cover the same days
  6–10 with the same seed and code, yet differ: ₹488.00 vs ₹425.65, a 13% gap. That is run-to-run noise from LLM
  answers and timing (offers, bundles and manager approvals land at different hours). The on-vs-off gaps here
  (29–39%) are larger than that noise. But this is still one pair per window, not a confidence interval.
- Regret is measured against the best *fixed* arm in hindsight per batch. Negative values mean the policy beat every
  fixed arm (day 7 on, for example).
- Do not compare these numbers with earlier results. Those runs inherited offers across resets (fixed here, D60).
  They also came from code before D47's demand model.
- Not measured here: profit and waste. Use `GET /curve` and inventory's outcomes for those.

# B2B experiment (D73): `b2b_10.json`

One run of `python scripts/experiment.py --b2b-compare --days 10 --seed 42` on 2026-12-31, 04:58–05:24 UTC. It used
its own freshly started, empty compose stack (`dsd-b2bx`), not the demo stack. The same 10 days ran twice with
learning on, each from an empty store: first without businesses, then with three simulated businesses (a café, a
hotel and a grocer, `scripts/b2b_night.py`) answering the B2B agent's offers each night before the last selling hour.

- Services: docker images built from main `2a32245` (#47, D72). Scripts: `experiment.py` and `b2b_night.py` as merged
  in #48 (`a5daea0`). Models: as in the learning runs above (`gpt-4.1-mini` for the B2B agent and the negotiator).
- The Business page shows these numbers from `web/src/pages/b2bExperiment.json`, a copy that a web test checks
  against this file.

| Days 1–10 | Without businesses | With businesses | Change |
|---|---|---|---|
| Units wasted | 190 | 100 | −90 (−47%) |
| Waste value (at cost) | ₹8,301 | ₹4,163 | −₹4,138 |
| Revenue | ₹1,58,499 | ₹1,62,819.75 | +₹4,320.75 |
| Gross margin | ₹45,398 | ₹45,580.75 | +₹182.75 |
| Margin after waste | ₹37,097 | ₹41,417.75 | +₹4,320.75 (+11.6%) |
| Given away in discounts | ₹18,880 | ₹20,934.25 | +₹2,054.25 |

The agent made 19 offers: 13 bought (2 at the opening price, 11 after bargaining), 4 ignored, 2 without a deal; the
businesses ordered ₹8,539. The 90 extra units sold match the 90 fewer wasted. The run also wrote 7 `b2b:` lessons
(4 active), for example "Cafés bought 1 of 1 dairy offers at about 12% off".

Caveats: one run each, so this is a single sample; learning and the model vary from run to run (the learning
runs above show how large that is). The buyers follow rules we wrote (D73). Most offers opened only about 4% below the
pack price, because D72's floor is a share of the way to the store's limit, not a discount; that is why 11 of the 13
needed bargaining.
