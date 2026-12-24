"""Stock the store: 20 SKUs and their deliveries, and put the clock back to day 1. Owner: A.

    uv run python scripts/seed.py                       # only if the store is empty
    uv run python scripts/seed.py --reset --days 30     # start again: ERASES sales, proposals, outcomes and events

An empty store also stocks itself when inventory starts. --reset covers A's services and the event streams; other
services clear their own data (memory: POST /admin/reset).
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


async def clear_events() -> None:
    """Empty the streams but keep the consumer groups, so running services carry on."""
    from dsd_common.redis_client import get_redis
    r = get_redis()
    async for stream in r.scan_iter("dsd.*"):
        for group in await r.xinfo_groups(stream):
            while pending := await r.xpending_range(stream, group["name"], min="-", max="+", count=500):
                await r.xack(stream, group["name"], *(p["message_id"] for p in pending))
        await r.xtrim(stream, maxlen=0, approximate=False)


async def main() -> None:
    p = argparse.ArgumentParser(description="Stock the store and put the clock back to day 1.")
    p.add_argument("--reset", action="store_true", help="erase the current store and the event streams first")
    p.add_argument("--days", type=int, default=30, help="days of deliveries (default 30)")
    p.add_argument("--seed", type=int, help="seed for the quantities delivered (default SIM_SEED)")
    args = p.parse_args()

    hostenv.load(ROOT)
    seed = args.seed if args.seed is not None else int(os.environ["SIM_SEED"])
    sys.path.insert(0, str(ROOT / "services" / "inventory"))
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
        await clock.reset()
        n = await store.reseed(args.days, seed)
        print(f"Stocked {n} batches for {args.days} days (seed {seed}). The clock is at day 1, {clock.OPEN_HOUR}:00.")
    finally:
        await close_redis()
        await store.engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
