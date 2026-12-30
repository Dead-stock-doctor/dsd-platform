"""Save or load a demo snapshot: a recorded run the site can show without running it again. Owner: C.

    uv run python scripts/demo_snapshot.py save [--dir demo/snapshot-seed42]   # from a stack that has run
    uv run python scripts/demo_snapshot.py load [--dir demo/snapshot-seed42]   # into any stack, in seconds
    uv run python scripts/seed.py --load-demo                                  # the same load

A snapshot is the rows of the inventory, orchestrator, memory, learning and simulator schemas (gzipped CSV, one file per
table), the simulated clock and café replies from Redis, and results/*.json. LangGraph's checkpoint tables are left
out: they are the graph's working state, not what the pages show. The simulator schema is in it because What-if replays
read its hourly sales and opening stock.

`load` needs the stack running (each service creates its tables at start). It empties those schemas, the storefront's
run data and the event streams, then copies the rows in; nothing is generated or typed in. manifest.json records the
seed, when the run was recorded and how many rows each table holds, and `load` checks the counts.
"""
import argparse
import asyncio
import gzip
import json
import os
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
DEFAULT_DIR = ROOT / "demo" / "snapshot-seed42"
SCHEMAS = ("inventory", "orchestrator", "memory", "learning", "simulator")
# Working state that is not shown, or that a service owns the meaning of (migration records).
SKIP = {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations", "alembic_version"}
REDIS_KEYS = ("sim:now",)
REDIS_PATTERNS = ("b2b:reply:*",)


def pg_dsn(url: str) -> str:
    """asyncpg wants a plain postgresql:// address; the services use SQLAlchemy's postgresql+asyncpg://."""
    return url.replace("postgresql+asyncpg://", "postgresql://", 1).replace("postgresql+psycopg://", "postgresql://", 1)


async def tables(conn) -> list[tuple[str, str]]:
    rows = await conn.fetch("SELECT schemaname, tablename FROM pg_tables WHERE schemaname = ANY($1::text[]) "
                            "ORDER BY schemaname, tablename", list(SCHEMAS))
    return [(r["schemaname"], r["tablename"]) for r in rows if r["tablename"] not in SKIP]


async def save(conn, redis, out: Path, seed: int) -> dict:
    # Replace what an earlier save wrote; keep anything else in the folder (its README).
    for old in ("db", "results"):
        if (out / old).exists():
            shutil.rmtree(out / old)
    for old in ("manifest.json", "redis.json"):
        (out / old).unlink(missing_ok=True)
    (out / "db").mkdir(parents=True)
    counts: dict[str, int] = {}
    for schema, table in await tables(conn):
        cols = [r["column_name"] for r in await conn.fetch(
            "SELECT column_name FROM information_schema.columns WHERE table_schema = $1 AND table_name = $2 "
            "ORDER BY ordinal_position", schema, table)]
        path = out / "db" / f"{schema}.{table}.csv.gz"
        with gzip.open(path, "wb") as f:
            async def write(chunk: bytes, f=f) -> None:
                f.write(chunk)
            await conn.copy_from_table(table, schema_name=schema, columns=cols, output=write, format="csv",
                                       header=True)
        counts[f"{schema}.{table}"] = await conn.fetchval(f'SELECT count(*) FROM "{schema}"."{table}"')
    kv: dict[str, dict] = {}
    keys = list(REDIS_KEYS)
    for pattern in REDIS_PATTERNS:
        keys += [k async for k in redis.scan_iter(pattern)]
    for key in keys:
        kind = await redis.type(key)
        if kind == "hash":
            kv[key] = {"type": "hash", "value": await redis.hgetall(key)}
        elif kind == "string":
            kv[key] = {"type": "string", "value": await redis.get(key)}
    (out / "redis.json").write_text(json.dumps(kv, indent=1, sort_keys=True) + "\n")
    results = ROOT / "results"
    if results.is_dir():
        (out / "results").mkdir()
        for f in sorted(results.glob("*.json")):
            shutil.copy2(f, out / "results" / f.name)
    recorded = await conn.fetchval("SELECT max(started_at) FROM learning.nightly_run") if \
        ("learning", "nightly_run") in await tables(conn) else None
    manifest = {"seed": seed, "recorded_at": (recorded or datetime.now(UTC)).isoformat(),
                "saved_at": datetime.now(UTC).isoformat(), "tables": counts, "redis_keys": len(kv)}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    return manifest


async def load(conn, redis, src: Path) -> dict:
    manifest = json.loads((src / "manifest.json").read_text())
    present = await tables(conn)
    missing = sorted(set(manifest["tables"]) - {f"{s}.{t}" for s, t in present})
    if missing:
        raise SystemExit(f"these tables do not exist yet (is every service running?): {', '.join(missing)}")
    async with conn.transaction():
        await conn.execute("SET LOCAL session_replication_role = replica")  # rows arrive in any order; FKs hold anyway
        await conn.execute("TRUNCATE " + ", ".join(f'"{s}"."{t}"' for s, t in present))
        for name in manifest["tables"]:
            schema, table = name.split(".", 1)
            path = src / "db" / f"{name}.csv.gz"
            with gzip.open(path, "rt", newline="") as f:
                header = f.readline().rstrip("\r\n").split(",")
            with gzip.open(path, "rb") as f:
                await conn.copy_to_table(table, schema_name=schema, source=f, columns=header, format="csv",
                                         header=True)
        # Serial ids carry on after the loaded rows.
        for seq in await conn.fetch(
                "SELECT s.relname AS seq, n.nspname AS schema, t.relname AS tab, a.attname AS col "
                "FROM pg_class s JOIN pg_depend d ON d.objid = s.oid JOIN pg_class t ON t.oid = d.refobjid "
                "JOIN pg_namespace n ON n.oid = t.relnamespace "
                "JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = d.refobjsubid "
                "WHERE s.relkind = 'S' AND n.nspname = ANY($1::text[])", list(SCHEMAS)):
            await conn.execute(
                f"SELECT setval('\"{seq['schema']}\".\"{seq['seq']}\"', "
                f"COALESCE((SELECT max(\"{seq['col']}\") FROM \"{seq['schema']}\".\"{seq['tab']}\"), 0) + 1, false)")
    for name, rows in manifest["tables"].items():
        schema, table = name.split(".", 1)
        got = await conn.fetchval(f'SELECT count(*) FROM "{schema}"."{table}"')
        if got != rows:
            raise SystemExit(f"{name}: loaded {got} rows, the snapshot has {rows}")
    for pattern in REDIS_PATTERNS:
        async for key in redis.scan_iter(pattern):
            await redis.delete(key)
    for key, item in json.loads((src / "redis.json").read_text()).items():
        await redis.delete(key)
        if item["type"] == "hash":
            await redis.hset(key, mapping=item["value"])
        else:
            await redis.set(key, item["value"])
    results = src / "results"
    if results.is_dir():
        (ROOT / "results").mkdir(exist_ok=True)
        for f in results.glob("*.json"):
            shutil.copy2(f, ROOT / "results" / f.name)
    return manifest


async def run(action: str, where: Path) -> dict:
    import asyncpg

    from dsd_common import hostenv
    from dsd_common.redis_client import close_redis, get_redis, init_redis

    hostenv.load(ROOT)
    init_redis(os.environ["REDIS_URL"])
    conn = await asyncpg.connect(pg_dsn(os.environ["DATABASE_URL"]))
    try:
        if action == "save":
            return await save(conn, get_redis(), where, int(os.environ.get("SIM_SEED", "42")))
        import seed  # scripts/seed.py: the same clean-up as a reset, before the rows come in
        await seed.clear_events()
        from sqlalchemy.ext.asyncio import create_async_engine
        engine = create_async_engine(os.environ["DATABASE_URL"])
        try:
            await seed.clear_storefront(engine)
        finally:
            await engine.dispose()
        return await load(conn, get_redis(), where)
    finally:
        await conn.close()
        await close_redis()


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("action", choices=["save", "load"])
    p.add_argument("--dir", type=Path, default=DEFAULT_DIR, help=f"snapshot folder (default {DEFAULT_DIR.relative_to(ROOT)})")
    args = p.parse_args()
    manifest = asyncio.run(run(args.action, args.dir))
    rows = sum(manifest["tables"].values())
    verb = "Saved" if args.action == "save" else "Loaded"
    print(f"{verb} {rows} rows in {len(manifest['tables'])} tables (seed {manifest['seed']}, recorded "
          f"{manifest['recorded_at'][:10]}) {'to' if args.action == 'save' else 'from'} {args.dir}")


if __name__ == "__main__":
    main()
