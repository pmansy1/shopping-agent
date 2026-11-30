"""Scripted demo: plays the agent's side over real MCP stdio connections.

Stands in for Claude until Claude Desktop is installed. The tool calls are the same ones Claude
would make, so if this works, the servers are ready. It runs the four beats of the Demo Plan.
"""

import sys
from collections.abc import Callable, Mapping
from typing import Any

from mcp import Client
from mcp.client.stdio import StdioServerParameters

from shopping_agent.domain.models import Frozen

COMMERCE_MODULE = "shopping_agent.mcp_servers.commerce"
PERSONA_MODULE = "shopping_agent.mcp_servers.persona"


class DemoSummary(Frozen):
    racer_stage: str | None
    purchase_total: str | None
    wrong_width_stage: str | None
    retry_was_replayed: bool


def server_params(module: str, env: Mapping[str, str]) -> StdioServerParameters:
    return StdioServerParameters(command=sys.executable, args=["-m", module], env=dict(env))


async def _call(client: Client, tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    result = await client.call_tool(tool, args or {})
    if result.is_error:
        raise RuntimeError(f"{tool} failed: {result.content[0].text}")
    return result.structured_content


async def _know_the_user(ctx: Client, say: Callable[[str], None]) -> dict[str, Any]:
    profile = await _call(ctx, "get_user_profile")
    activity = await _call(ctx, "get_recent_activity", {"weeks": 4})
    shoe = next(g for g in (await _call(ctx, "get_gear"))["shoes"] if g["primary"])
    race = (await _call(ctx, "get_upcoming_events"))["events"][0]
    say(f"[context] {profile['name']}: ~{activity['average_miles_per_week']} mi/week, "
        f"current shoe '{shoe['name']}' at {shoe['distance_miles']:.0f} mi, "
        f"{race['name']} ({race['distance']}, {race['surface']}) on {race['date']}.")
    return profile


async def _buy(shop: Client, sku: str, key: str) -> dict[str, Any]:
    cart = await _call(shop, "create_cart", {"items": [{"sku": sku, "quantity": 1}]})
    return await _call(shop, "checkout", {"cart_id": cart["cart_id"], "idempotency_key": key}) | {"_cart": cart}


def _sku_for(results: list[dict[str, Any]], product_id: str, width: str) -> str:
    product = next(p for p in results if p["product_id"] == product_id)
    return next(v["sku"] for v in product["variants"] if v["width"] == width)


async def run_demo(env: Mapping[str, str], say: Callable[[str], None] = print) -> DemoSummary:
    async with Client(server_params(PERSONA_MODULE, env)) as ctx, Client(server_params(COMMERCE_MODULE, env)) as shop:
        say('USER: "I need new running shoes."')
        profile = await _know_the_user(ctx, say)
        mandate = await _call(shop, "get_mandate")
        say(f"[mandate] {', '.join(mandate['allowed_categories'])}, max {mandate['max_per_order']} total, "
            f"{mandate['remaining']} remaining.")
        size, width = profile["shoe_size"], profile["shoe_width"]
        results = (await _call(shop, "search_products", {"category": "running_shoes", "size": size, "width": width}))["results"]
        say(f"[search] {len(results)} shoes in {size} {width}: " + ", ".join(p["name"] for p in results))
        await _call(shop, "save_purchase_profile", {"category": "running_shoes", "size": size, "width": width,
                                                    "quantity": 1, "required_attributes": {"surface": "road"},
                                                    "user_confirmed": True})
        say(f"[profile] user confirmed: running_shoes, {size} {width}, road, 1 pair.")

        say('\nBEAT 2 - USER: "What about the carbon racer?" ($149.99 sticker, under the $160 limit)')
        racer = await _buy(shop, _sku_for(results, "stride-vapor-carbon", width), "demo-racer")
        say(f"[server] {racer['status'].upper()} at {racer.get('stage')}: {' '.join(racer.get('reasons', []))}")

        say('\nBEAT 3 - USER: "OK, buy the Tempo 3."')
        tempo = await _buy(shop, _sku_for(results, "stride-tempo-3", width), "demo-tempo")
        order = tempo.get("order") or {}
        say(f"[server] {tempo['status'].upper()}: order {order.get('order_id')} total {order.get('total')} "
            f"({order.get('payment_provider')}: {order.get('payment_id')})")
        retry = await _call(shop, "checkout", {"cart_id": tempo["_cart"]["cart_id"], "idempotency_key": "demo-tempo"})
        say(f"[retry] same key again -> {retry['status']}, replayed={retry.get('replayed')} (no second charge)")

        say('\nBEAT 4 - USER: "Get the same shoe in standard width too."')
        tempo_all = await _call(shop, "get_product", {"product_id": "stride-tempo-3"})
        standard_sku = next(v["sku"] for v in tempo_all["variants"]
                            if v["size"] == size and v["width"] == "standard" and v["in_stock"] > 0)
        wrong = await _buy(shop, standard_sku, "demo-width")
        say(f"[server] {wrong['status'].upper()} at {wrong.get('stage')}: {' '.join(wrong.get('reasons', []))}")

    return DemoSummary(racer_stage=racer.get("stage"), purchase_total=order.get("total"),
                       wrong_width_stage=wrong.get("stage"), retry_was_replayed=bool(retry.get("replayed")))
