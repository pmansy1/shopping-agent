"""Price a cart. The customer pays the total, so mandates are checked against the total."""

from collections.abc import Sequence

from shopping_agent.config import DEFAULT_SHIPPING_CENTS, DEFAULT_TAX_RATE_BP
from shopping_agent.domain.models import CartLine, PriceBreakdown

BASIS_POINTS = 10_000


def compute_tax_cents(subtotal_cents: int, tax_rate_bp: int) -> int:
    """Tax in cents, rounded half up (integer math, no float error)."""
    return (subtotal_cents * tax_rate_bp + BASIS_POINTS // 2) // BASIS_POINTS


def compute_price(
    lines: Sequence[CartLine],
    tax_rate_bp: int = DEFAULT_TAX_RATE_BP,
    shipping_cents: int = DEFAULT_SHIPPING_CENTS,
) -> PriceBreakdown:
    subtotal = sum(line.line_total_cents for line in lines)
    tax = compute_tax_cents(subtotal, tax_rate_bp)
    shipping = shipping_cents if lines else 0
    return PriceBreakdown(
        subtotal_cents=subtotal,
        tax_cents=tax,
        shipping_cents=shipping,
        total_cents=subtotal + tax + shipping,
    )


def format_cents(cents: int) -> str:
    return f"${cents / 100:,.2f}"
