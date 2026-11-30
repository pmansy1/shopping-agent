"""Persona MCP server: read-only user context (stands in for Strava + Google Calendar in the demo).

Read-only on purpose: context tools can inform a purchase but never make one.
Spring 2027: same tools backed by real APIs (see Runner Data Sources note).
"""

import logging
import sys
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from shopping_agent.config import Settings
from shopping_agent.personas.loader import Persona, PersonaError, load_persona

MAX_WEEKS = 8


def build_persona_server(persona: Persona) -> MCPServer:
    server = MCPServer(
        "user-context",
        instructions="Read-only facts about the user (fitness activity, gear, calendar). Use them to "
                     "personalize recommendations, and tell the user which facts you used.",
    )

    @server.tool()
    def get_user_profile() -> dict[str, Any]:
        """The user's sizes and stated preferences."""
        return {"name": persona.name, "shoe_size": persona.shoe_size, "shoe_width": persona.shoe_width,
                "preferences": persona.preferences}

    @server.tool()
    def get_recent_activity(weeks: int = 4) -> dict[str, Any]:
        """Weekly running totals, most recent first (like Strava)."""
        if not 1 <= weeks <= MAX_WEEKS:
            raise ToolError(f"weeks must be between 1 and {MAX_WEEKS}.")
        recent = persona.weekly_mileage[:weeks]
        return {"weeks": [w.model_dump() for w in recent],
                "average_miles_per_week": round(sum(w.miles for w in recent) / len(recent), 1)}

    @server.tool()
    def get_gear() -> dict[str, Any]:
        """The user's shoes and how many miles each has (like Strava gear). Many runners replace shoes at 300-500 mi."""
        return {"shoes": [g.model_dump() for g in persona.gear]}

    @server.tool()
    def get_upcoming_events() -> dict[str, Any]:
        """Upcoming races from the user's calendar."""
        return {"events": [e.model_dump() for e in persona.events]}

    @server.tool()
    def get_recovery() -> dict[str, Any]:
        """Recovery / injury signals (like WHOOP)."""
        return persona.recovery.model_dump()

    return server


def main() -> None:  # pragma: no cover - exercised by the e2e test in a subprocess
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    try:
        persona = load_persona(Settings.from_env().persona)
    except PersonaError as exc:
        sys.exit(str(exc))
    build_persona_server(persona).run("stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
