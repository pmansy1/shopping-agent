"""End to end: both MCP servers launched as real stdio subprocesses (like Claude Desktop does)."""

import os
from datetime import UTC, datetime

import pytest

from shopping_agent.config import DEFAULT_PERSONA, DEMO_USER_ID
from shopping_agent.demo_flow import run_demo
from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository
from shopping_agent.store.seed import reset_database

pytestmark = pytest.mark.e2e


async def test_scripted_demo_runs_every_beat(tmp_path):
    db_path = tmp_path / "shop.db"
    reset_database(db_path, user_id=DEMO_USER_ID, now=datetime.now(UTC))
    # Pin persona and user so settings exported in the developer's shell cannot change the fixed assertions.
    env = {k: v for k, v in os.environ.items() if k != "STRIPE_SECRET_KEY"} | {
        "SHOPAGENT_DB": str(db_path), "SHOPAGENT_PERSONA": DEFAULT_PERSONA, "SHOPAGENT_USER": DEMO_USER_ID}
    lines: list[str] = []

    summary = await run_demo(env, say=lines.append)

    assert summary.racer_stage == "mandate"
    assert summary.purchase_total == "$156.88"
    assert summary.wrong_width_stage == "verifier"
    assert summary.retry_was_replayed
    assert any("412" in line for line in lines)  # used the shoe mileage from the persona

    repo = Repository(connect(db_path))
    assert len(repo.list_orders()) == 1  # the retry did not buy twice
