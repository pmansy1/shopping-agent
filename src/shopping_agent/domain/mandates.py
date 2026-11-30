"""Deterministic mandate enforcement. Runs in the server, never in the prompt."""

from collections.abc import Sequence
from datetime import datetime

from shopping_agent.domain.models import CartLine, Mandate, MandateDecision, PriceBreakdown
from shopping_agent.domain.pricing import format_cents


def _expiry_reasons(mandate: Mandate, now: datetime) -> list[str]:
    if now >= mandate.expires_at:
        return [f"The mandate expired on {mandate.expires_at:%Y-%m-%d %H:%M %Z}."]
    return []


def _category_reasons(mandate: Mandate, lines: Sequence[CartLine]) -> list[str]:
    allowed = ", ".join(mandate.allowed_categories)
    return [
        f"'{line.name}' is in category '{line.category}', which the mandate does not allow (allowed: {allowed})."
        for line in lines
        if line.category not in mandate.allowed_categories
    ]


def _quantity_reasons(mandate: Mandate, lines: Sequence[CartLine]) -> list[str]:
    quantity = sum(line.quantity for line in lines)
    if quantity > mandate.max_quantity:
        return [f"The cart has quantity {quantity}, but the mandate allows at most {mandate.max_quantity}."]
    return []


def _amount_reasons(mandate: Mandate, price: PriceBreakdown) -> list[str]:
    total = format_cents(price.total_cents)
    breakdown = (
        f"{format_cents(price.subtotal_cents)} + {format_cents(price.tax_cents)} tax"
        f" + {format_cents(price.shipping_cents)} shipping"
    )
    reasons = []
    if price.total_cents > mandate.max_per_order_cents:
        reasons.append(
            f"The order total is {total} ({breakdown}), which is over the mandate's per-order limit of "
            f"{format_cents(mandate.max_per_order_cents)}. The limit applies to the total, not the sticker price."
        )
    # Skip the budget reason when it would just repeat the per-order limit (fresh mandate).
    if price.total_cents > mandate.remaining_cents and mandate.remaining_cents < mandate.max_per_order_cents:
        reasons.append(
            f"The order total is {total}, but only {format_cents(mandate.remaining_cents)} "
            "is remaining in the mandate's budget."
        )
    return reasons


def check_mandate(
    mandate: Mandate,
    lines: Sequence[CartLine],
    price: PriceBreakdown,
    now: datetime,
) -> MandateDecision:
    """Return every reason the purchase is outside the mandate (empty = allowed)."""
    if not lines:
        return MandateDecision(allowed=False, reasons=("The cart is empty.",))
    reasons = (
        _expiry_reasons(mandate, now)
        + _category_reasons(mandate, lines)
        + _quantity_reasons(mandate, lines)
        + _amount_reasons(mandate, price)
    )
    return MandateDecision(allowed=not reasons, reasons=tuple(reasons))
