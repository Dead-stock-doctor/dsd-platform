"""Stock the store: 20 SKUs and their deliveries, and put the clock back to day 1. Owner: A.

    uv run python scripts/seed.py                       # only if the store is empty
    uv run python scripts/seed.py --reset --days 30     # start again: ERASES sales, proposals, outcomes and events
    uv run python scripts/seed.py --reset --reset-learning   # ... and what memory and learning have learned (ENV=dev)
    uv run python scripts/seed.py --load-demo           # load the recorded 10-day demo run (demo/snapshot-seed42)

An empty store also stocks itself when inventory starts. --reset covers A's services, the orchestrator's runs, actions
and offers (and its LangGraph checkpoints), the storefront's orders, bargains and demo window, and the event streams
(D60): a new run never inherits an old run's offers or orders. Registered businesses stay unless --reset-businesses.
--reset-learning also empties memory (lessons, posteriors) and learning (regret, outcomes, nightly runs) through their
dev-only POST /admin/reset.
"""
import argparse
import asyncio
import os
import sys
from pathlib import Path

from dsd_common import hostenv

ROOT = Path(__file__).resolve().parents[1]
async def clear_simulator(engine) -> None:
    """Empty every table of the simulator schema, so a table added later cannot keep yesterday's data. A stale
    shelf_sale (D45) made the next run replay the old run's sales and skip noting its opening stock."""
    from sqlalchemy import text
    async with engine.begin() as conn:
        tables = list(await conn.scalars(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'simulator' ORDER BY tablename")))
        if tables:
            await conn.execute(text("TRUNCATE " + ", ".join(f'simulator."{t}"' for t in tables)))


# LangGraph's migration table says which checkpoint tables exist; emptying it would replay migrations on restart.
KEEP_ORCHESTRATOR = {"checkpoint_migrations"}


# Registered businesses and their KYC documents are accounts, not a run's data: kept unless --reset-businesses.
KEEP_STOREFRONT = {"business", "document"}


async def clear_storefront(engine, businesses: bool = False) -> list[str]:
    """Empty the storefront's orders, order lines, bargains and demo window. A leftover order pointed at batches the
    new run does not have, and a leftover deal let a café take the old run's price."""
    from sqlalchemy import text
    async with engine.begin() as conn:
        tables = [t for t in await conn.scalars(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'storefront' ORDER BY tablename"))
            if businesses or t not in KEEP_STOREFRONT]
        if tables:
            await conn.execute(text("TRUNCATE " + ", ".join(f'storefront."{t}"' for t in tables)))
    return tables


async def clear_orchestrator(engine) -> list[str]:
    """Empty the orchestrator's runs, actions, offer sales and checkpoints. A leftover open offer made
    offers_sent(batch_id, sim_day) refuse the next run's offers, and a leftover run id made a new run a repeat (D60)."""
    from sqlalchemy import text
    async with engine.begin() as conn:
        tables = [t for t in await conn.scalars(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'orchestrator' ORDER BY tablename"))
            if t not in KEEP_ORCHESTRATOR]
        if tables:
            await conn.execute(text("TRUNCATE " + ", ".join(f'orchestrator."{t}"' for t in tables)))
    return tables


def reset_learning(memory_url: str, learning_url: str, transport=None) -> None:
    """Clear lessons and posteriors (memory) and regret, outcomes and nightly runs (learning). Dev only."""
    import httpx
    with httpx.Client(timeout=30, transport=transport) as c:
        for name, url in (("memory", memory_url), ("learning", learning_url)):
            r = c.post(f"{url.rstrip('/')}/admin/reset")
            if r.status_code != 200:
                raise SystemExit(f"{name} refused the reset ({r.status_code}): {r.text[:200]}")


async def clear_events() -> None:
    """Empty the streams but keep the consumer groups, so running services carry on."""
    from dsd_common.redis_client import get_redis
    r = get_redis()
    async for stream in r.scan_iter("dsd.*"):
        for group in await r.xinfo_groups(stream):
            while pending := await r.xpending_range(stream, group["name"], min="-", max="+", count=500):
                await r.xack(stream, group["name"], *(p["message_id"] for p in pending))
        await r.xtrim(stream, maxlen=0, approximate=False)
    async for key in r.scan_iter("b2b:reply:*"):  # café replies from the last run (D58); batch ids repeat
        await r.delete(key)


async def main() -> None:
    p = argparse.ArgumentParser(description="Stock the store and put the clock back to day 1.")
    p.add_argument("--reset", action="store_true", help="erase the current store and the event streams first")
    p.add_argument("--reset-learning", action="store_true",
                   help="with --reset: also clear memory's lessons and posteriors and learning's regret (ENV=dev)")
    p.add_argument("--reset-businesses", action="store_true",
                   help="with --reset, also erase registered businesses and their KYC documents")
    p.add_argument("--load-demo", nargs="?", const="demo/snapshot-seed42", metavar="DIR",
                   help="instead of stocking, load a recorded demo run (default demo/snapshot-seed42; see "
                        "scripts/demo_snapshot.py)")
    p.add_argument("--days", type=int, default=30, help="days of deliveries (default 30)")
    p.add_argument("--seed", type=int, help="seed for the quantities delivered (default SIM_SEED)")
    args = p.parse_args()
    if args.load_demo:
        import demo_snapshot  # scripts/demo_snapshot.py
        snap = Path(args.load_demo)
        manifest = await demo_snapshot.run("load", snap if snap.is_absolute() else ROOT / snap)
        print(f"Loaded the demo run recorded {manifest['recorded_at'][:10]} (seed {manifest['seed']}): "
              f"{sum(manifest['tables'].values())} rows.")
        return

    if args.reset_businesses and not args.reset:
        p.error("--reset-businesses needs --reset")
    if args.reset_learning and not args.reset:
        p.error("--reset-learning needs --reset")
    hostenv.load(ROOT)
    seed = args.seed if args.seed is not None else int(os.environ["SIM_SEED"])
    from siblings import repo  # dsd-inventory, cloned next to dsd-platform

    sys.path.insert(0, str(repo("dsd-inventory")))
    from sqlalchemy import func, select

    from app import store  # inventory's
    from app.models import Batch
    from dsd_common import clock
    from dsd_common.db import create_tables
    from dsd_common.redis_client import close_redis

    try:
        await create_tables(store.engine, store.Base.metadata, schema=store.SCHEMA)
        async with store.Session() as s:
            existing = await s.scalar(select(func.count()).select_from(Batch))
        if existing and not args.reset:
            print(f"The store already has {existing} batches. Use --reset to erase it and start again.")
            return
        await clear_events()
        await clear_simulator(store.engine)
        if args.reset:
            await clear_orchestrator(store.engine)
            await clear_storefront(store.engine, businesses=args.reset_businesses)
        if args.reset_learning:
            reset_learning(os.environ["MEMORY_URL"], os.environ["LEARNING_URL"])
        await clock.reset()
        n = await store.reseed(args.days, seed)
        print(f"Stocked {n} batches for {args.days} days (seed {seed}). The clock is at day 1, {clock.OPEN_HOUR}:00.")
    finally:
        await close_redis()
        await store.engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
