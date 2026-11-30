"""Reset the demo store: fresh database, catalog, and the demo user's mandate."""

from datetime import datetime, timedelta
from pathlib import Path

from shopping_agent.config import DEMO_MANDATE_DAYS, DEMO_MANDATE_LIMIT_CENTS
from shopping_agent.domain.models import Mandate
from shopping_agent.store.catalog import CATALOG
from shopping_agent.store.db import connect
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


def _remove_db_files(db_path: Path) -> None:
    for suffix in ("", "-wal", "-shm"):
        Path(f"{db_path}{suffix}").unlink(missing_ok=True)


def reset_database(db_path: Path, user_id: str, now: datetime) -> None:
    _remove_db_files(db_path)
    conn = connect(db_path)
    try:
        repo = Repository(conn)
        with repo.transaction():
            for product, variants in CATALOG:
                repo.upsert_product(product, variants)
            repo.save_mandate(demo_mandate(user_id, now))
            repo.add_audit(user_id, "store_reset", {"products": len(CATALOG)}, now)
    finally:
        conn.close()
