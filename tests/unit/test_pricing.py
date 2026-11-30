"""Pricing: the mandate is checked against the TOTAL the customer pays."""

import pytest

from shopping_agent.domain.models import CartLine
from shopping_agent.domain.pricing import compute_price, format_cents


def _line(price_cents: int, quantity: int = 1) -> CartLine:
    return CartLine(
        sku="SKU-1",
        product_id="p1",
        name="Test Shoe",
        category="running_shoes",
        size="10.5",
        width="wide",
        color="blue",
        unit_price_cents=price_cents,
        quantity=quantity,
        attributes={},
    )


def test_demo_shoe_total_includes_tax_and_shipping():
    price = compute_price((_line(13_999),))
    assert price.subtotal_cents == 13_999
    assert price.tax_cents == 889  # 6.35% of 139.99 = 8.889 -> 8.89
    assert price.shipping_cents == 800
    assert price.total_cents == 15_688  # $156.88


def test_carbon_racer_sticker_under_limit_but_total_over():
    price = compute_price((_line(14_999),))
    assert price.total_cents == 16_751  # $167.51 > $160 mandate


def test_quantity_multiplies_subtotal():
    price = compute_price((_line(1_000, quantity=3),))
    assert price.subtotal_cents == 3_000


def test_empty_cart_has_no_shipping():
    price = compute_price(())
    assert price.total_cents == 0
    assert price.shipping_cents == 0


def test_tax_rounds_half_up():
    # 100 cents * 6.35% = 6.35 -> 6 ; 1000 * 6.35% = 63.5 -> 64
    assert compute_price((_line(1_000),)).tax_cents == 64


def test_custom_rates():
    price = compute_price((_line(10_000),), tax_rate_bp=0, shipping_cents=0)
    assert price.total_cents == 10_000


@pytest.mark.parametrize(
    ("cents", "expected"),
    [(15_688, "$156.88"), (0, "$0.00"), (5, "$0.05"), (100_000, "$1,000.00")],
)
def test_format_cents(cents, expected):
    assert format_cents(cents) == expected
