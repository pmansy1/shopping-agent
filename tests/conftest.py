"""Shared fixtures: a fresh seeded SQLite store per test, a fixed clock, fake payments."""

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from shopping_agent.domain.models import PurchaseProfile
from shopping_agent.payments.fake import FakePaymentProvider
from shopping_agent.services.shopping import ShoppingService
from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository
from shopping_agent.store.seed import reset_database

USER = "demo-user"
NOW = datetime(2026, 12, 8, 13, 30, tzinfo=UTC)

TEMPO_WIDE = "stride-tempo-3-10.5-wide-blue"
TEMPO_STANDARD = "stride-tempo-3-10.5-standard-blue"
RACER_WIDE = "stride-vapor-carbon-10.5-wide-orange"
HEADPHONES = "quietwave-anc-300-black"

DEMO_PROFILE = PurchaseProfile(
    category="running_shoes",
    size="10.5",
    width="wide",
    quantity=1,
    required_attributes={"surface": "road"},
)


@pytest.fixture
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "shop.db"
    reset_database(path, user_id=USER, now=NOW)
    return path


@pytest.fixture
def repo(db_path: Path) -> Iterator[Repository]:
    conn = connect(db_path)
    try:
        yield Repository(conn)
    finally:
        conn.close()


@pytest.fixture
def service(repo: Repository) -> ShoppingService:
    return ShoppingService(repo=repo, payments=FakePaymentProvider(), user_id=USER, clock=lambda: NOW)
