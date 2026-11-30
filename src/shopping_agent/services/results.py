"""Typed results returned by the shopping service."""

from typing import Literal

from shopping_agent.domain.models import (
    Cart,
    Frozen,
    MandateDecision,
    Order,
    Product,
    Variant,
    VerifierDecision,
)

CheckoutStage = Literal["cart", "price", "verifier", "mandate", "stock", "payment"]


class ProductMatch(Frozen):
    product: Product
    variants: tuple[Variant, ...]


class CartResult(Frozen):
    """A priced cart plus advisory pre-checks. Checkout runs the checks again."""

    cart: Cart
    mandate_check: MandateDecision
    verifier_check: VerifierDecision


class CheckoutResult(Frozen):
    status: Literal["completed", "refused"]
    stage: CheckoutStage | None = None
    reasons: tuple[str, ...] = ()
    order: Order | None = None
    replayed: bool = False

    @classmethod
    def refused(cls, stage: CheckoutStage, *reasons: str) -> "CheckoutResult":
        return cls(status="refused", stage=stage, reasons=tuple(reasons))

    @classmethod
    def completed(cls, order: Order, replayed: bool = False) -> "CheckoutResult":
        return cls(status="completed", order=order, replayed=replayed)
