"""scripts/demo_snapshot.py (D65): save, then load into an emptied database, gives back the same rows and clock."""
import importlib.util
import json
import os
from pathlib import Path

import asyncpg
import pytest
from fakeredis import FakeAsyncRedis

from .conftest import on_postgres

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
_spec = importlib.util.spec_from_file_location("demo_snapshot", SCRIPTS / "demo_snapshot.py")
snap = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(snap)


def test_the_address_asyncpg_needs():
    assert snap.pg_dsn("postgresql+asyncpg://u:p@h:5/d") == "postgresql://u:p@h:5/d"


@on_postgres
async def test_save_then_load_restores_rows_sequences_and_the_clock(tmp_path):
    conn = await asyncpg.connect(snap.pg_dsn(os.environ["TEST_DATABASE_URL"]))
    redis = FakeAsyncRedis(decode_responses=True)
    try:
        for schema in snap.SCHEMAS:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
            await conn.execute(f'CREATE SCHEMA "{schema}"')
        await conn.execute("CREATE TABLE inventory.sale (id serial PRIMARY KEY, batch_id text, price float8)")
        await conn.execute("CREATE TABLE learning.nightly_run (sim_day int PRIMARY KEY, started_at timestamptz)")
        await conn.execute("CREATE TABLE orchestrator.checkpoints (thread_id text)")  # working state: not saved
        await conn.execute("CREATE TABLE memory.lesson (id text PRIMARY KEY, advice text, tags jsonb)")
        await conn.execute("INSERT INTO inventory.sale (batch_id, price) VALUES ('B-1', 42.5), ('B-2', 30)")
        await conn.execute("INSERT INTO learning.nightly_run VALUES (1, '2026-12-30T10:00:00Z')")
        await conn.execute("INSERT INTO orchestrator.checkpoints VALUES ('r1')")
        await conn.execute("""INSERT INTO memory.lesson VALUES ('L1', 'Cut 30%, "rainy" days', '{"a": [1, 2]}')""")
        await redis.hset("sim:now", mapping={"day": 10, "hour": 21})
        await redis.set("b2b:reply:B-1", '{"text": "no"}')

        (tmp_path / "s" / "db").mkdir(parents=True)
        (tmp_path / "s" / "db" / "inventory.gone.csv.gz").write_text("from an earlier save")
        (tmp_path / "s" / "README.md").write_text("kept")
        manifest = await snap.save(conn, redis, tmp_path / "s", seed=42)
        assert (tmp_path / "s" / "README.md").read_text() == "kept"
        assert not (tmp_path / "s" / "db" / "inventory.gone.csv.gz").exists()
        assert manifest["seed"] == 42 and manifest["recorded_at"].startswith("2026-12-30T10:00:00")
        assert manifest["tables"] == {"inventory.sale": 2, "learning.nightly_run": 1, "memory.lesson": 1}
        assert json.loads((tmp_path / "s" / "manifest.json").read_text())["tables"]["inventory.sale"] == 2

        await conn.execute("TRUNCATE inventory.sale, learning.nightly_run, memory.lesson")
        await conn.execute("INSERT INTO inventory.sale (batch_id, price) VALUES ('stale', 1)")  # emptied by load
        await redis.hset("sim:now", mapping={"day": 1, "hour": 8})
        await redis.set("b2b:reply:OLD", "x")

        await snap.load(conn, redis, tmp_path / "s")
        assert [tuple(r) for r in await conn.fetch("SELECT id, batch_id, price FROM inventory.sale ORDER BY id")] == [
            (1, "B-1", 42.5), (2, "B-2", 30.0)]
        assert await conn.fetchval("SELECT advice FROM memory.lesson") == 'Cut 30%, "rainy" days'
        assert json.loads(await conn.fetchval("SELECT tags::text FROM memory.lesson")) == {"a": [1, 2]}
        # the next sale gets a new id, not one of the loaded ones
        assert await conn.fetchval("INSERT INTO inventory.sale (batch_id, price) VALUES ('B-3', 1) RETURNING id") == 3
        assert await redis.hgetall("sim:now") == {"day": "10", "hour": "21"}
        assert await redis.get("b2b:reply:B-1") == '{"text": "no"}' and await redis.get("b2b:reply:OLD") is None
    finally:
        for schema in snap.SCHEMAS:
            await conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        await conn.close()


@on_postgres
async def test_load_refuses_when_a_table_is_missing(tmp_path):
    (tmp_path / "s").mkdir()
    (tmp_path / "s" / "manifest.json").write_text(json.dumps({"seed": 42, "tables": {"inventory.nope": 1}}))
    conn = await asyncpg.connect(snap.pg_dsn(os.environ["TEST_DATABASE_URL"]))
    try:
        with pytest.raises(SystemExit, match="inventory.nope"):
            await snap.load(conn, FakeAsyncRedis(decode_responses=True), tmp_path / "s")
    finally:
        await conn.close()
