"""Turn domain models into plain dicts for the agent (MCP) and the web page. Money shown as '$x.yz'."""

from typing import Any

from shopping_agent.domain.models import Cart, CartLine, Mandate, Order, PriceBreakdown, Variant
from shopping_agent.domain.pricing import format_cents
from shopping_agent.services.results import CartResult, CheckoutResult, ProductMatch


def price_dict(price: PriceBreakdown) -> dict[str, Any]:
    return {
        "subtotal": format_cents(price.subtotal_cents),
        "tax": format_cents(price.tax_cents),
        "shipping": format_cents(price.shipping_cents),
        "total": format_cents(price.total_cents),
        "total_cents": price.total_cents,
    }


def variant_dict(variant: Variant) -> dict[str, Any]:
    return {
        "sku": variant.sku, "size": variant.size, "width": variant.width, "color": variant.color,
        "price": format_cents(variant.price_cents), "price_cents": variant.price_cents, "in_stock": variant.stock,
    }


def product_dict(match: ProductMatch) -> dict[str, Any]:
    p = match.product
    return {
        "product_id": p.id, "name": p.name, "brand": p.brand, "category": p.category,
        "description": p.description, "attributes": dict(p.attributes),
        "variants": [variant_dict(v) for v in match.variants],
    }


def line_dict(line: CartLine) -> dict[str, Any]:
    return {
        "sku": line.sku, "name": line.name, "category": line.category, "size": line.size,
        "width": line.width, "color": line.color, "quantity": line.quantity,
        "unit_price": format_cents(line.unit_price_cents), "attributes": dict(line.attributes),
    }


def mandate_dict(mandate: Mandate) -> dict[str, Any]:
    return {
        "allowed_categories": list(mandate.allowed_categories),
        "max_quantity_per_order": mandate.max_quantity,
        "max_per_order": format_cents(mandate.max_per_order_cents),
        "budget": format_cents(mandate.budget_cents),
        "spent": format_cents(mandate.spent_cents),
        "remaining": format_cents(mandate.remaining_cents),
        "remaining_cents": mandate.remaining_cents,
        "expires_at": mandate.expires_at.isoformat(),
        "note": "Limits apply to the TOTAL the customer pays, including tax and shipping.",
    }


def cart_dict(result: CartResult) -> dict[str, Any]:
    cart: Cart = result.cart
    ready = result.mandate_check.allowed and result.verifier_check.passed
    return {
        "cart_id": cart.id,
        "lines": [line_dict(line) for line in cart.lines],
        "price": price_dict(cart.price),
        "prechecks": {
            "mandate": {"allowed": result.mandate_check.allowed, "reasons": list(result.mandate_check.reasons)},
            "verifier": {"passed": result.verifier_check.passed, "issues": list(result.verifier_check.issues)},
        },
        "next_step": (
            "Show the user the exact item, size and TOTAL, and ask them to confirm before calling checkout."
            if ready else
            "This cart will be refused at checkout. Explain the reasons to the user instead of retrying."
        ),
    }


def order_dict(order: Order) -> dict[str, Any]:
    return {
        "order_id": order.id, "lines": [line_dict(line) for line in order.lines],
        **price_dict(order.price),
        "payment_id": order.payment_id, "payment_provider": order.payment_provider,
        "created_at": order.created_at.isoformat(),
    }


def checkout_dict(result: CheckoutResult) -> dict[str, Any]:
    if result.status == "completed" and result.order is not None:
        return {"status": "completed", "replayed": result.replayed, "order": order_dict(result.order)}
    return {
        "status": "refused",
        "stage": result.stage,
        "reasons": list(result.reasons),
        "message": "The server refused this purchase. Tell the user why; do not try to work around it.",
    }
