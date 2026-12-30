# Demo snapshot: seed 42 (D65)

One real simulated run, saved so any stack can show it in seconds. Nothing here is typed in by hand.

## How it was recorded

On a separate compose stack (never the demo stack), with real models:

```bash
uv run python scripts/experiment.py --days 10 --seed 42 --out results/curve_demo.json -v
uv run python scripts/demo_snapshot.py save
```

`experiment.py` runs ten days with learning off, resets the store and memory, then ten days with learning on.
`run_day.py --manager approve` approves manager-tier proposals as proposed, recorded as `DEMO_MANAGER_EMAIL`
(`demo-manager@` the allowed sign-in domain). Recorded after D68, so every outcome carries the batch's whole-life sales and the Business page's money is complete.
`manifest.json` gives the seed, when the run finished (`recorded_at`, the
last night's start) and the row count of every table.

## What is in it

- `db/<schema>.<table>.csv.gz`: every row of the inventory, orchestrator, memory, learning and simulator schemas
  (LangGraph checkpoints and Alembic versions are left out).
- `redis.json`: the simulated clock (`sim:now`) and the cafés' replies (`b2b:reply:*`).
- `results/`: the experiment's curve files.

The store is reset between the two halves, so inventory, orchestrator and the simulator hold the learning-on half;
learning's outcomes, replays and curve hold both.

## Load it

```bash
uv run python scripts/seed.py --load-demo      # or: scripts/demo_snapshot.py load
```

The stack must be migrated (services started once). Loading empties those schemas, the storefront's run data and the
event streams, copies the rows back, resets id sequences and checks each table's row count against the manifest.
Registered businesses and accounts are kept.
