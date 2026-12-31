"""Tests of the platform's scripts (moved here from dsd-inventory and dsd-learning when the monorepo was split).

seed.py works on dsd-inventory's tables through its code, so these tests load it the same way: from a dsd-inventory
clone next to dsd-platform (`make clone-all`), or DSD_INVENTORY_DIR. SQLite by default; set TEST_DATABASE_URL to run
the Postgres tests. They empty the schemas they touch: never point TEST_DATABASE_URL at a store you want to keep.
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from siblings import repo  # noqa: E402

sys.path.insert(0, str(repo("dsd-inventory")))
_db = Path(tempfile.mkdtemp()) / "test.db"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite+aiosqlite:///{_db.as_posix()}"

import pytest  # noqa: E402

on_postgres = pytest.mark.skipif("TEST_DATABASE_URL" not in os.environ, reason="needs TEST_DATABASE_URL")
