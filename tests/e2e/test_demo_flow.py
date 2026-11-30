"""End to end: both MCP servers launched as real stdio subprocesses (like Claude Desktop does)."""

import os
from datetime import UTC, datetime

import pytest

from shopping_agent.demo_flow import run_demo
from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository
from shopping_agent.store.seed import reset_database

pytestmark = pytest.mark.e2e


async def test_scripted_demo_runs_every_beat(tmp_path):
    db_path = tmp_path / "shop.db"
    reset_database(db_path, user_id="demo-user", now=datetime.now(UTC))
    env = {k: v for k, v in os.environ.items() if k != "STRIPE_SECRET_KEY"} | {"SHOPAGENT_DB": str(db_path)}
    lines: list[str] = []

    summary = await run_demo(env, say=lines.append)

    assert summary.racer_stage == "mandate"
    assert summary.purchase_total == "$156.88"
    assert summary.wrong_width_stage == "verifier"
    assert summary.retry_was_replayed
    assert any("412" in line for line in lines)  # used the shoe mileage from the persona

    repo = Repository(connect(db_path))
    assert len(repo.list_orders()) == 1  # the retry did not buy twice
