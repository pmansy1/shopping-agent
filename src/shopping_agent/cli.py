"""`shopagent` command: reset | web | demo | mcp-config."""

import argparse
import asyncio
import json
import os
import sys
from datetime import UTC, datetime

from dotenv import load_dotenv

from shopping_agent.config import PROJECT_ROOT, ConfigError, Settings
from shopping_agent.demo_flow import COMMERCE_MODULE, PERSONA_MODULE, run_demo
from shopping_agent.store.seed import reset_database


def _reset(settings: Settings) -> None:
    reset_database(settings.db_path, user_id=settings.user_id, now=datetime.now(UTC))
    print(f"Store reset: {settings.db_path} (catalog + $160 demo mandate for '{settings.user_id}').")


def _web(settings: Settings, port: int) -> None:  # pragma: no cover - starts a server
    import uvicorn

    from shopping_agent.store.db import connect
    from shopping_agent.store.repository import Repository
    from shopping_agent.web.app import create_app

    print(f"Store dashboard: http://127.0.0.1:{port}/")
    uvicorn.run(create_app(Repository(connect(settings.db_path)), settings.user_id), host="127.0.0.1", port=port)


def _mcp_config(settings: Settings) -> None:
    """Config for Claude Desktop / Claude Code. Secrets stay in .env, never in this file."""
    # Absolute path: the MCP client launches the server from its own working directory.
    env = {"SHOPAGENT_DB": str(settings.db_path.expanduser().resolve()), "SHOPAGENT_PERSONA": settings.persona,
           "SHOPAGENT_USER": settings.user_id}

    def entry(module: str) -> dict[str, object]:
        return {"command": sys.executable, "args": ["-m", module], "env": env}

    print(json.dumps({"mcpServers": {"commerce": entry(COMMERCE_MODULE), "user-context": entry(PERSONA_MODULE)}},
                     indent=2))


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="shopagent", description="Capstone shopping-agent demo tools")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("reset", help="Recreate the store database with the catalog and demo mandate")
    web = sub.add_parser("web", help="Run the store dashboard (orders, mandate, audit log)")
    web.add_argument("--port", type=int, default=8000)
    demo = sub.add_parser("demo", help="Run the scripted demo over real MCP connections")
    demo.add_argument("--no-reset", action="store_true", help="Keep existing orders")
    sub.add_parser("mcp-config", help="Print MCP server config for Claude Desktop / Claude Code")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    load_dotenv(PROJECT_ROOT / ".env")
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        print(f"Configuration error: {exc}", file=sys.stderr)
        return 2
    if args.command == "reset":
        _reset(settings)
    elif args.command == "web":  # pragma: no cover
        _web(settings, args.port)
    elif args.command == "demo":  # pragma: no cover - covered by the e2e test via run_demo
        if not args.no_reset:
            _reset(settings)
        asyncio.run(run_demo(dict(os.environ)))
    elif args.command == "mcp-config":
        _mcp_config(settings)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
