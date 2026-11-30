"""Mandates: deterministic, server-side purchase authority checks."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from shopping_agent.domain.mandates import check_mandate
from shopping_agent.domain.models import CartLine, Mandate
from shopping_agent.domain.pricing import compute_price

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


def _mandate(**overrides) -> Mandate:
    fields = {
        "id": "m1",
        "user_id": "demo-user",
        "allowed_categories": ("running_shoes",),
        "max_quantity": 1,
        "max_per_order_cents": 16_000,
        "budget_cents": 16_000,
        "spent_cents": 0,
        "expires_at": NOW + timedelta(days=12),
    }
    return Mandate(**(fields | overrides))


def _line(price_cents=13_999, category="running_shoes", quantity=1) -> CartLine:
    return CartLine(
        sku="SKU-1",
        product_id="p1",
        name="Test",
        category=category,
        size="10.5",
        width="wide",
        color=None,
        unit_price_cents=price_cents,
        quantity=quantity,
        attributes={},
    )


def _check(mandate, *lines):
    return check_mandate(mandate, lines, compute_price(lines), NOW)


def test_allows_purchase_inside_mandate():
    decision = _check(_mandate(), _line())
    assert decision.allowed
    assert decision.reasons == ()


def test_refuses_when_total_with_tax_and_shipping_exceeds_limit():
    decision = _check(_mandate(), _line(price_cents=14_999))
    assert not decision.allowed
    assert any("$167.51" in r and "$160.00" in r for r in decision.reasons)


def test_fresh_mandate_reports_over_limit_once():
    decision = _check(_mandate(), _line(price_cents=14_999))
    assert len(decision.reasons) == 1


def test_refuses_expired_mandate():
    decision = _check(_mandate(expires_at=NOW - timedelta(seconds=1)), _line())
    assert not decision.allowed
    assert any("expired" in r for r in decision.reasons)


def test_refuses_category_outside_scope():
    decision = _check(_mandate(), _line(price_cents=1_899, category="headphones"))
    assert not decision.allowed
    assert any("headphones" in r for r in decision.reasons)


def test_refuses_too_many_items():
    decision = _check(_mandate(max_per_order_cents=100_000, budget_cents=100_000), _line(quantity=2))
    assert not decision.allowed
    assert any("quantity" in r for r in decision.reasons)


def test_refuses_when_remaining_budget_too_small():
    decision = _check(_mandate(budget_cents=30_000, spent_cents=15_688, max_per_order_cents=30_000), _line())
    assert not decision.allowed
    assert any("remaining" in r for r in decision.reasons)


def test_refuses_empty_cart():
    decision = _check(_mandate())
    assert not decision.allowed


def test_reports_every_failing_reason():
    decision = _check(
        _mandate(expires_at=NOW - timedelta(days=1)),
        _line(price_cents=50_000, category="headphones", quantity=2),
    )
    assert len(decision.reasons) >= 4


def test_mandate_is_immutable():
    mandate = _mandate()
    with pytest.raises(ValidationError):
        mandate.spent_cents = 999  # type: ignore[misc]


def test_mandate_rejects_negative_amounts():
    with pytest.raises(ValidationError):
        _mandate(budget_cents=-1)


def test_remaining_cents():
    assert _mandate(budget_cents=30_000, spent_cents=10_000).remaining_cents == 20_000
