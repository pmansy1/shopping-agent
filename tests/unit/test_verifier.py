"""Verifier: catches purchases that are allowed by the mandate but wrong for the user."""

import pytest
from pydantic import ValidationError

from shopping_agent.domain.models import CartLine, PurchaseProfile
from shopping_agent.domain.verifier import verify_cart

PROFILE = PurchaseProfile(
    category="running_shoes",
    size="10.5",
    width="wide",
    quantity=1,
    required_attributes={"surface": "road"},
)


def _line(**overrides) -> CartLine:
    fields = {
        "sku": "SKU-1",
        "product_id": "p1",
        "name": "Tempo 3",
        "category": "running_shoes",
        "size": "10.5",
        "width": "wide",
        "color": "blue",
        "unit_price_cents": 13_999,
        "quantity": 1,
        "attributes": {"surface": "road"},
    }
    return CartLine(**(fields | overrides))


def test_passes_when_cart_matches_profile():
    decision = verify_cart(PROFILE, (_line(),))
    assert decision.passed
    assert decision.issues == ()


def test_flags_wrong_width():
    decision = verify_cart(PROFILE, (_line(width="standard"),))
    assert not decision.passed
    assert any("width" in i for i in decision.issues)


def test_flags_wrong_size():
    decision = verify_cart(PROFILE, (_line(size="11"),))
    assert any("size" in i for i in decision.issues)


def test_flags_wrong_category():
    decision = verify_cart(PROFILE, (_line(category="headphones"),))
    assert any("category" in i for i in decision.issues)


def test_flags_missing_required_attribute():
    decision = verify_cart(PROFILE, (_line(attributes={"surface": "trail"}),))
    assert any("surface" in i for i in decision.issues)


def test_flags_wrong_quantity():
    decision = verify_cart(PROFILE, (_line(quantity=2),))
    assert any("quantity" in i for i in decision.issues)


def test_fails_without_confirmed_profile():
    decision = verify_cart(None, (_line(),))
    assert not decision.passed
    assert any("profile" in i for i in decision.issues)


def test_fails_on_empty_cart():
    assert not verify_cart(PROFILE, ()).passed


def test_profile_without_size_does_not_check_size():
    profile = PurchaseProfile(category="headphones", quantity=1)
    line = _line(category="headphones", size=None, width=None, attributes={})
    assert verify_cart(profile, (line,)).passed


def test_profile_rejects_zero_quantity():
    with pytest.raises(ValidationError):
        PurchaseProfile(category="running_shoes", quantity=0)


def test_required_color_is_checked_against_the_variant_color():
    profile = PROFILE.model_copy(update={"required_attributes": {"color": "black"}})
    assert verify_cart(profile, (_line(color="black"),)).passed


def test_flags_wrong_variant_color():
    profile = PROFILE.model_copy(update={"required_attributes": {"color": "black"}})
    decision = verify_cart(profile, (_line(color="blue"),))
    assert not decision.passed
    assert decision.issues == ("'Tempo 3' has color 'blue', but the user confirmed color 'black'.",)


@pytest.mark.parametrize("key, value", [("width", "wide"), ("size", "10.5")])
def test_required_size_or_width_attribute_reads_the_variant(key, value):
    profile = PurchaseProfile(category="running_shoes", quantity=1, required_attributes={key: value})
    line = _line(attributes={})  # size/width live on the variant, not in product attributes
    assert verify_cart(profile, (line,)).passed
