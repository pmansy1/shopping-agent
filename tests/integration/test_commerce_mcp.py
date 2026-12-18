"""Commerce MCP server, called the way Claude Desktop will call it (in-process client)."""

from mcp import Client

from shopping_agent.mcp_servers.commerce import build_commerce_server
from tests.conftest import RACER_WIDE, TEMPO_WIDE

EXPECTED_TOOLS = {
    "search_products", "get_product", "get_mandate", "save_purchase_profile",
    "create_cart", "checkout", "get_order",
}
CONFIRMED_PROFILE = {
    "category": "running_shoes", "size": "10.5", "width": "wide", "quantity": 1,
    "required_attributes": {"surface": "road"}, "user_confirmed": True,
}


async def _call(client, name, args=None):
    return await client.call_tool(name, args or {})


async def test_exposes_expected_tools_and_no_approval_tool(service):
    async with Client(build_commerce_server(service)) as client:
        tools = (await client.list_tools()).tools
        assert {t.name for t in tools} == EXPECTED_TOOLS
        assert not any("approve" in t.name for t in tools)


async def test_identity_never_comes_from_tool_arguments(service):
    async with Client(build_commerce_server(service)) as client:
        for tool in (await client.list_tools()).tools:
            props = set((tool.input_schema or {}).get("properties", {}))
            assert not props & {"user", "user_id", "email", "user_email"}, tool.name


async def test_full_purchase_flow(service):
    async with Client(build_commerce_server(service)) as client:
        found = await _call(client, "search_products", {"query": "tempo", "size": "10.5", "width": "wide"})
        skus = [v["sku"] for p in found.structured_content["results"] for v in p["variants"]]
        assert TEMPO_WIDE in skus

        assert not (await _call(client, "save_purchase_profile", CONFIRMED_PROFILE)).is_error

        cart = (await _call(client, "create_cart", {"items": [{"sku": TEMPO_WIDE, "quantity": 1}]})).structured_content
        assert cart["price"]["total"] == "$156.88"
        assert cart["prechecks"]["mandate"]["allowed"] is True

        done = (await _call(client, "checkout", {"cart_id": cart["cart_id"], "idempotency_key": "k1"})).structured_content
        assert done["status"] == "completed"
        order = (await _call(client, "get_order", {"order_id": done["order"]["order_id"]})).structured_content
        assert order["total"] == "$156.88"


async def test_racer_is_refused_with_reason(service):
    async with Client(build_commerce_server(service)) as client:
        await _call(client, "save_purchase_profile", CONFIRMED_PROFILE)
        cart = (await _call(client, "create_cart", {"items": [{"sku": RACER_WIDE, "quantity": 1}]})).structured_content
        assert cart["prechecks"]["mandate"]["allowed"] is False
        result = (await _call(client, "checkout", {"cart_id": cart["cart_id"], "idempotency_key": "k"})).structured_content
        assert result["status"] == "refused"
        assert result["stage"] == "mandate"
        assert any("$167.51" in r for r in result["reasons"])


async def test_profile_requires_user_confirmation(service):
    async with Client(build_commerce_server(service)) as client:
        result = await _call(client, "save_purchase_profile", CONFIRMED_PROFILE | {"user_confirmed": False})
        assert result.is_error
        assert "confirm" in result.content[0].text


async def test_unknown_sku_is_a_friendly_error(service):
    async with Client(build_commerce_server(service)) as client:
        result = await _call(client, "create_cart", {"items": [{"sku": "nope", "quantity": 1}]})
        assert result.is_error
        assert "search_products" in result.content[0].text


async def test_unknown_product_and_order(service):
    async with Client(build_commerce_server(service)) as client:
        assert (await _call(client, "get_product", {"product_id": "nope"})).is_error
        assert (await _call(client, "get_order", {"order_id": "nope"})).is_error


async def test_get_product_and_mandate(service):
    async with Client(build_commerce_server(service)) as client:
        product = (await _call(client, "get_product", {"product_id": "stride-tempo-3"})).structured_content
        assert product["name"] == "Stride Labs Tempo 3"
        mandate = (await _call(client, "get_mandate")).structured_content
        assert mandate["remaining"] == "$160.00"
        assert mandate["allowed_categories"] == ["running_shoes"]


async def test_negative_max_price_is_rejected(service):
    async with Client(build_commerce_server(service)) as client:
        assert (await _call(client, "search_products", {"max_price": -5})).is_error


async def test_overlapping_tool_calls_do_not_share_the_connection_at_once(service):
    """Sync tools run on worker threads; the shared SQLite connection must see one call at a time."""
    import asyncio
    import threading
    import time

    active, peak, lock = [0], [0], threading.Lock()
    original = service.get_mandate

    def slow_get_mandate():
        with lock:
            active[0] += 1
            peak[0] = max(peak[0], active[0])
        time.sleep(0.05)
        try:
            return original()
        finally:
            with lock:
                active[0] -= 1

    service.get_mandate = slow_get_mandate
    async with Client(build_commerce_server(service)) as client:
        await asyncio.gather(*(_call(client, "get_mandate") for _ in range(4)))
    assert peak[0] == 1
