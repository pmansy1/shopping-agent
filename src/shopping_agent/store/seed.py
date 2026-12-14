"""Reset the demo store in place: fresh tables, catalog, and the demo user's mandate."""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from shopping_agent.config import DEMO_MANDATE_DAYS, DEMO_MANDATE_LIMIT_CENTS
from shopping_agent.domain.models import Mandate
from shopping_agent.store.catalog import CATALOG
from shopping_agent.store.db import SCHEMA, connect
from shopping_agent.store.repository import Repository


def demo_mandate(user_id: str, now: datetime) -> Mandate:
    """'Running shoes, 1 pair, at most $160 total, valid for 3 weeks.'"""
    return Mandate(
        id=f"mandate-{user_id}",
        user_id=user_id,
        allowed_categories=("running_shoes",),
        max_quantity=1,
        max_per_order_cents=DEMO_MANDATE_LIMIT_CENTS,
        budget_cents=DEMO_MANDATE_LIMIT_CENTS,
        spent_cents=0,
        expires_at=now + timedelta(days=DEMO_MANDATE_DAYS),
    )


# Children before parents, so foreign keys never block a drop.
_TABLES = ("variants", "products", "mandates", "profiles", "carts", "orders", "audit_events")


def _rebuild_schema(conn: sqlite3.Connection) -> None:
    """Drop and recreate every table inside the SAME file.

    Deleting the file instead would leave running servers (dashboard, MCP servers) reading
    the deleted copy, so they would never see the reset or anything written after it.
    """
    drops = "".join(f"DROP TABLE IF EXISTS {table};" for table in _TABLES)
    conn.executescript(f"BEGIN IMMEDIATE;{drops}{SCHEMA}COMMIT;")


def reset_database(db_path: Path, user_id: str, now: datetime) -> None:
    conn = connect(db_path)
    try:
        _rebuild_schema(conn)
        repo = Repository(conn)
        with repo.transaction():
            for product, variants in CATALOG:
                repo.upsert_product(product, variants)
            repo.save_mandate(demo_mandate(user_id, now))
            repo.add_audit(user_id, "store_reset", {"products": len(CATALOG)}, now)
    finally:
        conn.close()
