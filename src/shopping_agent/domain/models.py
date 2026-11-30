"""Immutable domain models. Money is always integer cents."""

from collections.abc import Mapping
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

NonNegativeCents = Field(ge=0)


class Frozen(BaseModel):
    """Base for all domain models: immutable and strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Variant(Frozen):
    sku: str = Field(min_length=1)
    product_id: str = Field(min_length=1)
    size: str | None = None
    width: str | None = None
    color: str | None = None
    price_cents: int = NonNegativeCents
    stock: int = Field(ge=0)


class Product(Frozen):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    brand: str
    category: str = Field(min_length=1)
    description: str
    attributes: Mapping[str, str] = Field(default_factory=dict)


class CartLine(Frozen):
    sku: str = Field(min_length=1)
    product_id: str
    name: str
    category: str
    size: str | None
    width: str | None
    color: str | None
    unit_price_cents: int = NonNegativeCents
    quantity: int = Field(ge=1, le=10)
    attributes: Mapping[str, str]

    @property
    def line_total_cents(self) -> int:
        return self.unit_price_cents * self.quantity


class PriceBreakdown(Frozen):
    subtotal_cents: int = NonNegativeCents
    tax_cents: int = NonNegativeCents
    shipping_cents: int = NonNegativeCents
    total_cents: int = NonNegativeCents


class Mandate(Frozen):
    """User-granted purchase authority: how much, on what, until when."""

    id: str
    user_id: str
    allowed_categories: tuple[str, ...] = Field(min_length=1)
    max_quantity: int = Field(ge=1)
    max_per_order_cents: int = NonNegativeCents
    budget_cents: int = NonNegativeCents
    spent_cents: int = NonNegativeCents
    expires_at: datetime

    @field_validator("expires_at")
    @classmethod
    def _require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        return value

    @property
    def remaining_cents(self) -> int:
        return max(self.budget_cents - self.spent_cents, 0)


class PurchaseProfile(Frozen):
    """What the user confirmed they want. The model proposes structure, not authority."""

    category: str = Field(min_length=1)
    size: str | None = None
    width: str | None = None
    quantity: int = Field(default=1, ge=1, le=10)
    required_attributes: Mapping[str, str] = Field(default_factory=dict)


class Cart(Frozen):
    id: str
    user_id: str
    lines: tuple[CartLine, ...]
    price: PriceBreakdown
    status: str = Field(pattern="^(open|ordered)$")
    created_at: datetime


class Order(Frozen):
    id: str
    user_id: str
    cart_id: str
    idempotency_key: str
    lines: tuple[CartLine, ...]
    price: PriceBreakdown
    payment_id: str
    payment_provider: str
    created_at: datetime


class MandateDecision(Frozen):
    allowed: bool
    reasons: tuple[str, ...] = ()


class VerifierDecision(Frozen):
    passed: bool
    issues: tuple[str, ...] = ()
