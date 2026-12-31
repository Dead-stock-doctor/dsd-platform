"""scripts/seed.py --reset empties the orchestrator and the storefront's run data too, and --reset-learning asks memory and learning to forget (D60)."""
import asyncio
import importlib.util
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from app import store

from .conftest import on_postgres

SEED = Path(__file__).resolve().parents[1] / "scripts" / "seed.py"
_spec = importlib.util.spec_from_file_location("seed_script", SEED)
seed = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(seed)


def test_reset_learning_calls_both_admin_resets():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, json={"ok": True})

    seed.reset_learning("http://memory:8005/", "http://learning:8006", transport=httpx.MockTransport(handler))
    assert calls == ["http://memory:8005/admin/reset", "http://learning:8006/admin/reset"]


def test_reset_learning_stops_when_a_service_refuses():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, json={"detail": "reset allowed only when ENV=dev"})

    with pytest.raises(SystemExit, match="memory refused"):
        seed.reset_learning("http://memory:8005", "http://learning:8006", transport=httpx.MockTransport(handler))


@on_postgres
async def test_clear_orchestrator_empties_runs_actions_offers_and_checkpoints():
    async with store.engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS orchestrator CASCADE"))
        await conn.execute(text("CREATE SCHEMA orchestrator"))
        await conn.execute(text("CREATE TABLE orchestrator.run (run_id text PRIMARY KEY)"))
        await conn.execute(text("CREATE TABLE orchestrator.action (proposal_id text PRIMARY KEY,"
                                " run_id text NOT NULL REFERENCES orchestrator.run, status text)"))
        await conn.execute(text("CREATE TABLE orchestrator.offer_sale (event_id text PRIMARY KEY,"
                                " proposal_id text NOT NULL REFERENCES orchestrator.action)"))
        await conn.execute(text("CREATE TABLE orchestrator.checkpoints (thread_id text)"))
        await conn.execute(text("CREATE TABLE orchestrator.checkpoint_migrations (v int)"))
        await conn.execute(text("INSERT INTO orchestrator.run VALUES ('r1')"))
        await conn.execute(text("INSERT INTO orchestrator.action VALUES ('p1', 'r1', 'open')"))
        await conn.execute(text("INSERT INTO orchestrator.offer_sale VALUES ('e1', 'p1')"))
        await conn.execute(text("INSERT INTO orchestrator.checkpoints VALUES ('r1')"))
        await conn.execute(text("INSERT INTO orchestrator.checkpoint_migrations VALUES (1), (2)"))

    cleared = await seed.clear_orchestrator(store.engine)

    assert set(cleared) == {"run", "action", "offer_sale", "checkpoints"}
    async with store.engine.begin() as conn:
        for t in ("run", "action", "offer_sale", "checkpoints"):
            assert await conn.scalar(text(f"SELECT count(*) FROM orchestrator.{t}")) == 0
        # LangGraph's migration record stays, or its setup would replay migrations on restart.
        assert await conn.scalar(text("SELECT count(*) FROM orchestrator.checkpoint_migrations")) == 2
        await conn.execute(text("DROP SCHEMA orchestrator CASCADE"))
    await store.engine.dispose()


@on_postgres
async def test_clear_orchestrator_without_the_schema_does_nothing():
    async with store.engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS orchestrator CASCADE"))
    assert await seed.clear_orchestrator(store.engine) == []
    await store.engine.dispose()


async def _make_storefront(conn):
    await conn.execute(text("DROP SCHEMA IF EXISTS storefront CASCADE"))
    await conn.execute(text("CREATE SCHEMA storefront"))
    await conn.execute(text("CREATE TABLE storefront.business (id text PRIMARY KEY)"))
    await conn.execute(text("CREATE TABLE storefront.document (id text PRIMARY KEY,"
                            " business_id text NOT NULL REFERENCES storefront.business)"))
    await conn.execute(text("CREATE TABLE storefront.shop_order (id text PRIMARY KEY)"))
    await conn.execute(text("CREATE TABLE storefront.order_line (order_id text NOT NULL"
                            " REFERENCES storefront.shop_order, position int, batch_id text)"))
    await conn.execute(text("CREATE TABLE storefront.deal (id text PRIMARY KEY,"
                            " business_id text NOT NULL REFERENCES storefront.business)"))
    await conn.execute(text("CREATE TABLE storefront.demo_window (id int PRIMARY KEY)"))
    await conn.execute(text("INSERT INTO storefront.business VALUES ('b1')"))
    await conn.execute(text("INSERT INTO storefront.document VALUES ('d1', 'b1')"))
    await conn.execute(text("INSERT INTO storefront.shop_order VALUES ('o1')"))
    await conn.execute(text("INSERT INTO storefront.order_line VALUES ('o1', 0, 'B-MILK-001')"))
    await conn.execute(text("INSERT INTO storefront.deal VALUES ('x1', 'b1')"))
    await conn.execute(text("INSERT INTO storefront.demo_window VALUES (1)"))


async def _counts(conn):
    return {t: await conn.scalar(text(f"SELECT count(*) FROM storefront.{t}"))
            for t in ("business", "document", "shop_order", "order_line", "deal", "demo_window")}


@on_postgres
async def test_clear_storefront_empties_orders_deals_and_the_window_but_keeps_businesses():
    async with store.engine.begin() as conn:
        await _make_storefront(conn)
    cleared = await seed.clear_storefront(store.engine)
    assert set(cleared) == {"shop_order", "order_line", "deal", "demo_window"}
    async with store.engine.begin() as conn:
        assert await _counts(conn) == {"business": 1, "document": 1, "shop_order": 0, "order_line": 0, "deal": 0,
                                       "demo_window": 0}
        await conn.execute(text("DROP SCHEMA storefront CASCADE"))
    await store.engine.dispose()


@on_postgres
async def test_clear_storefront_with_businesses_empties_every_table():
    async with store.engine.begin() as conn:
        await _make_storefront(conn)
    await seed.clear_storefront(store.engine, businesses=True)
    async with store.engine.begin() as conn:
        assert set((await _counts(conn)).values()) == {0}
        await conn.execute(text("DROP SCHEMA storefront CASCADE"))
    await store.engine.dispose()


@on_postgres
async def test_clear_storefront_without_the_schema_does_nothing():
    async with store.engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS storefront CASCADE"))
    assert await seed.clear_storefront(store.engine) == []
    await store.engine.dispose()


def test_reset_businesses_needs_reset(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["seed.py", "--reset-businesses"])
    with pytest.raises(SystemExit):
        asyncio.run(seed.main())
    assert "--reset-businesses needs --reset" in capsys.readouterr().err
