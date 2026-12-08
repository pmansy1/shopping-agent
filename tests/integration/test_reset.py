"""Reset must refresh the store in place, so servers that are already running see the new state."""

from pathlib import Path

from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository
from shopping_agent.store.seed import reset_database
from tests.conftest import DEMO_PROFILE, NOW, USER


def test_reset_keeps_the_same_database_file(db_path: Path):
    inode_before = db_path.stat().st_ino
    reset_database(db_path, user_id=USER, now=NOW)
    assert db_path.stat().st_ino == inode_before


def test_open_connection_sees_the_reset_store(db_path: Path):
    conn = connect(db_path)  # opened before the reset, like the running dashboard
    running_server = Repository(conn)
    try:
        running_server.save_profile(USER, DEMO_PROFILE, NOW)
        running_server.add_audit(USER, "profile_saved", {}, NOW)

        reset_database(db_path, user_id=USER, now=NOW)

        assert running_server.get_profile(USER) is None
        assert [event["event"] for event in running_server.list_audit()] == ["store_reset"]
        assert running_server.get_mandate(USER).spent_cents == 0
        assert running_server.get_variant("stride-tempo-3-10.5-wide-black") is not None
    finally:
        conn.close()


def test_reset_restarts_audit_ids(db_path: Path):
    reset_database(db_path, user_id=USER, now=NOW)
    conn = connect(db_path)
    try:
        assert [row["id"] for row in conn.execute("SELECT id FROM audit_events")] == [1]
    finally:
        conn.close()
