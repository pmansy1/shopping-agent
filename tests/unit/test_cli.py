"""CLI: reset the store, print MCP client config."""

import json

from shopping_agent.cli import main
from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository


def test_reset_creates_seeded_store(tmp_path, monkeypatch, capsys):
    db_path = tmp_path / "shop.db"
    monkeypatch.setenv("SHOPAGENT_DB", str(db_path))
    assert main(["reset"]) == 0
    repo = Repository(connect(db_path))
    assert repo.get_mandate("demo-user").budget_cents == 16_000
    assert len(repo.search_products()) >= 10
    assert "Store reset" in capsys.readouterr().out


def test_mcp_config_prints_both_servers_with_absolute_paths(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHOPAGENT_DB", str(tmp_path / "shop.db"))
    assert main(["mcp-config"]) == 0
    config = json.loads(capsys.readouterr().out)
    servers = config["mcpServers"]
    assert set(servers) == {"commerce", "user-context"}
    assert servers["commerce"]["command"].startswith("/")
    assert servers["commerce"]["env"]["SHOPAGENT_DB"] == str(tmp_path / "shop.db")
    assert "STRIPE_SECRET_KEY" not in json.dumps(config)


def test_bad_config_returns_error_code(monkeypatch, capsys):
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_live_nope")
    assert main(["reset"]) == 2
    assert "TEST key" in capsys.readouterr().err


def test_mcp_config_carries_the_configured_user(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("SHOPAGENT_DB", str(tmp_path / "shop.db"))
    monkeypatch.setenv("SHOPAGENT_USER", "alice")
    assert main(["mcp-config"]) == 0
    servers = json.loads(capsys.readouterr().out)["mcpServers"]
    assert all(s["env"]["SHOPAGENT_USER"] == "alice" for s in servers.values())


def test_mcp_config_makes_a_relative_db_path_absolute(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("SHOPAGENT_DB", "data/shop.db")
    assert main(["mcp-config"]) == 0
    db = json.loads(capsys.readouterr().out)["mcpServers"]["commerce"]["env"]["SHOPAGENT_DB"]
    assert db == str((tmp_path / "data" / "shop.db").resolve())
