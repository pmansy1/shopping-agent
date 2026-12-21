"""Commerce MCP server: the agent's only way to buy. Mandates and the verifier are enforced here.

There is deliberately no `approve` tool and no user/email argument: identity comes from
server configuration, and approval comes from the human, not from a tool the agent can call.
"""

import logging
import sys
import threading
from datetime import UTC, datetime
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import BaseModel, Field, ValidationError

from shopping_agent import presenters
from dotenv import load_dotenv

from shopping_agent.config import PROJECT_ROOT, ConfigError, Settings
from shopping_agent.domain.models import PurchaseProfile
from shopping_agent.payments.factory import build_payment_provider
from shopping_agent.services.errors import ServiceError
from shopping_agent.services.shopping import ShoppingService
from shopping_agent.store.db import connect
from shopping_agent.store.repository import Repository

logger = logging.getLogger(__name__)

INSTRUCTIONS = """You are a personal shopping agent with LIMITED purchase authority.
1. Learn what the user needs (use any user-context tools you have).
2. search_products to find options; explain why one fits.
3. Ask the user to confirm category, size, width and quantity, then save_purchase_profile(user_confirmed=true).
4. create_cart, then show the user the exact item and the TOTAL (tax + shipping included) and ask for a yes.
5. checkout only after the user says yes. If the server refuses, explain the reasons. Never try to work around a refusal.
Check get_mandate to see what you are allowed to spend."""


class CartItem(BaseModel):
    sku: str = Field(min_length=1, max_length=200, description="Variant SKU from search_products")
    quantity: int = Field(default=1, ge=1, le=10)


def _to_cents(dollars: float | None) -> int | None:
    return None if dollars is None else round(dollars * 100)


def build_commerce_server(service: ShoppingService) -> MCPServer:
    server = MCPServer("commerce", instructions=INSTRUCTIONS)
    # Sync tools run on worker threads but share one SQLite connection; one call at a time keeps
    # transactions from interleaving (a write joining another call's transaction, BEGIN failing).
    service_lock = threading.Lock()

    def guard(fn):
        """Run one service call at a time; convert expected failures into friendly tool errors."""
        try:
            with service_lock:
                return fn()
        except ServiceError as exc:
            raise ToolError(str(exc)) from exc
        except ValidationError as exc:
            raise ToolError(f"Invalid input: {exc.errors()[0]['msg']}") from exc

    @server.tool()
    def search_products(query: str = "", category: str | None = None, size: str | None = None,
                        width: str | None = None, max_price: float | None = None) -> dict[str, Any]:
        """Search the store. Returns products with in-stock variants (each has a SKU, size, width, color, price).
        Categories include running_shoes, running_accessories, rain_jackets, headphones. Widths: standard, wide.
        max_price is the sticker price in dollars (tax and shipping are added at checkout)."""
        matches = guard(lambda: service.search_products(query, category, size, width, _to_cents(max_price)))
        return {"count": len(matches), "results": [presenters.product_dict(m) for m in matches]}

    @server.tool()
    def get_product(product_id: str) -> dict[str, Any]:
        """Full details for one product, including every variant and its stock."""
        return presenters.product_dict(guard(lambda: service.get_product(product_id)))

    @server.tool()
    def get_mandate() -> dict[str, Any]:
        """What the user has authorized you to buy: categories, quantity, spending limits and expiry."""
        return presenters.mandate_dict(guard(service.get_mandate))

    @server.tool()
    def save_purchase_profile(category: str, user_confirmed: bool, size: str | None = None,
                              width: str | None = None, quantity: int = 1,
                              required_attributes: dict[str, str] | None = None) -> dict[str, Any]:
        """Record what the user CONFIRMED they want. The verifier checks every cart against it.
        Only call with user_confirmed=true after the user explicitly agreed to these details."""
        if not user_confirmed:
            raise ToolError("Ask the user to confirm the category, size, width and quantity first.")
        profile = guard(lambda: PurchaseProfile(category=category, size=size, width=width, quantity=quantity,
                                                required_attributes=required_attributes or {}))
        return {"saved": guard(lambda: service.save_purchase_profile(profile)).model_dump(mode="json")}

    @server.tool()
    def create_cart(items: list[CartItem]) -> dict[str, Any]:
        """Create a cart from SKUs. Returns the TOTAL (with tax + shipping) and pre-checks against the
        mandate and the confirmed profile. Show the user the total before checkout."""
        result = guard(lambda: service.create_cart([(i.sku, i.quantity) for i in items]))
        return presenters.cart_dict(result)

    @server.tool()
    def checkout(cart_id: str, idempotency_key: str) -> dict[str, Any]:
        """Buy a cart after the user said yes. The server re-checks the verifier and the mandate and may
        refuse. Use a new idempotency_key per purchase; reuse the same key when retrying the same purchase.
        If a checkout errors or its outcome is unclear, retry the SAME cart_id; a new cart is a new payment."""
        return presenters.checkout_dict(guard(lambda: service.checkout(cart_id, idempotency_key)))

    @server.tool()
    def get_order(order_id: str) -> dict[str, Any]:
        """Look up a completed order."""
        return presenters.order_dict(guard(lambda: service.get_order(order_id)))

    return server


def main() -> None:  # pragma: no cover - exercised by the e2e test in a subprocess
    logging.basicConfig(level=logging.INFO, stream=sys.stderr)
    load_dotenv(PROJECT_ROOT / ".env")  # STRIPE_SECRET_KEY lives here, never in the MCP client config
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        sys.exit(f"Configuration error: {exc}")
    if not settings.db_path.exists():
        sys.exit(f"Store database not found at {settings.db_path}. Run `uv run shopagent reset` first.")
    service = ShoppingService(
        repo=Repository(connect(settings.db_path)),
        payments=build_payment_provider(settings),
        user_id=settings.user_id,
        clock=lambda: datetime.now(UTC),
    )
    build_commerce_server(service).run("stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
