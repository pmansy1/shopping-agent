"""Row <-> model conversion helpers for the SQLite repository."""

import json
import sqlite3
from datetime import datetime

from shopping_agent.domain.models import (
    Cart,
    CartLine,
    Mandate,
    Order,
    PriceBreakdown,
    Product,
    Variant,
)


def dump_lines(lines: tuple[CartLine, ...]) -> str:
    return json.dumps([line.model_dump(mode="json") for line in lines])


def load_lines(raw: str) -> tuple[CartLine, ...]:
    return tuple(CartLine.model_validate(item) for item in json.loads(raw))


def product_from_row(row: sqlite3.Row) -> Product:
    return Product(
        id=row["id"],
        name=row["name"],
        brand=row["brand"],
        category=row["category"],
        description=row["description"],
        attributes=json.loads(row["attributes_json"]),
    )


def variant_from_row(row: sqlite3.Row) -> Variant:
    return Variant(**{key: row[key] for key in ("sku", "product_id", "size", "width", "color", "price_cents", "stock")})


def mandate_from_row(row: sqlite3.Row) -> Mandate:
    return Mandate(
        id=row["id"],
        user_id=row["user_id"],
        allowed_categories=tuple(json.loads(row["allowed_categories_json"])),
        max_quantity=row["max_quantity"],
        max_per_order_cents=row["max_per_order_cents"],
        budget_cents=row["budget_cents"],
        spent_cents=row["spent_cents"],
        expires_at=datetime.fromisoformat(row["expires_at"]),
    )


def cart_from_row(row: sqlite3.Row) -> Cart:
    return Cart(
        id=row["id"],
        user_id=row["user_id"],
        lines=load_lines(row["lines_json"]),
        price=PriceBreakdown.model_validate_json(row["price_json"]),
        status=row["status"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )


def order_from_row(row: sqlite3.Row) -> Order:
    return Order(
        id=row["id"],
        user_id=row["user_id"],
        cart_id=row["cart_id"],
        idempotency_key=row["idempotency_key"],
        lines=load_lines(row["lines_json"]),
        price=PriceBreakdown.model_validate_json(row["price_json"]),
        payment_id=row["payment_id"],
        payment_provider=row["payment_provider"],
        created_at=datetime.fromisoformat(row["created_at"]),
    )
