"""Persona MCP server: fake but realistic user context (stands in for Strava + calendar)."""

import pytest
from mcp import Client

from shopping_agent.mcp_servers.persona import build_persona_server
from shopping_agent.personas.loader import PERSONA_NAMES, PersonaError, load_persona


@pytest.mark.parametrize("name", PERSONA_NAMES)
def test_every_persona_file_is_valid(name):
    assert load_persona(name).name


@pytest.mark.parametrize("bad", ["../secrets", "ROAD", "", "nope"])
def test_rejects_unknown_or_unsafe_persona_names(bad):
    with pytest.raises(PersonaError):
        load_persona(bad)


async def test_demo_persona_tools():
    async with Client(build_persona_server(load_persona("road_half"))) as client:
        tools = {t.name for t in (await client.list_tools()).tools}
        assert tools == {"get_user_profile", "get_recent_activity", "get_gear", "get_upcoming_events", "get_recovery"}
        assert (await client.call_tool("get_recovery", {})).structured_content["status"] == "normal"

        profile = (await client.call_tool("get_user_profile", {})).structured_content
        assert profile["shoe_size"] == "10.5"
        assert profile["shoe_width"] == "wide"

        gear = (await client.call_tool("get_gear", {})).structured_content
        assert gear["shoes"][0]["distance_miles"] >= 400
        assert gear["shoes"][0]["primary"] is True

        events = (await client.call_tool("get_upcoming_events", {})).structured_content
        assert events["events"][0]["distance"] == "half_marathon"

        activity = (await client.call_tool("get_recent_activity", {"weeks": 2})).structured_content
        assert len(activity["weeks"]) == 2


async def test_activity_weeks_are_bounded():
    async with Client(build_persona_server(load_persona("road_half"))) as client:
        assert (await client.call_tool("get_recent_activity", {"weeks": 0})).is_error
        assert (await client.call_tool("get_recent_activity", {"weeks": 99})).is_error
