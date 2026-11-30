"""Repository: the only code that talks SQL. Returns immutable domain models."""

import json
import sqlite3
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from typing import Any

from shopping_agent.domain.models import Cart, Mandate, Order, Product, PurchaseProfile, Variant
from shopping_agent.store.serialization import (
    cart_from_row,
    dump_lines,
    mandate_from_row,
    order_from_row,
    product_from_row,
    variant_from_row,
)


class StockError(Exception):
    """Raised when stock ran out between the check and the write."""


class Repository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """BEGIN IMMEDIATE takes the write lock up front so checkouts are serialized."""
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        self._conn.execute("COMMIT")

    # ---- catalog --------------------------------------------------------------

    def upsert_product(self, product: Product, variants: tuple[Variant, ...]) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO products VALUES (?, ?, ?, ?, ?, ?)",
            (product.id, product.name, product.brand, product.category, product.description,
             json.dumps(dict(product.attributes))),
        )
        self._conn.executemany(
            "INSERT OR REPLACE INTO variants VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(v.sku, v.product_id, v.size, v.width, v.color, v.price_cents, v.stock) for v in variants],
        )

    def search_products(self, query: str = "", category: str | None = None) -> tuple[Product, ...]:
        pattern = f"%{query.strip().lower()}%"
        rows = self._conn.execute(
            """SELECT * FROM products
               WHERE (lower(name) LIKE ? OR lower(brand) LIKE ? OR lower(description) LIKE ?
                      OR lower(category) LIKE ? OR lower(attributes_json) LIKE ?)
                 AND (? IS NULL OR category = ?)
               ORDER BY name""",
            (pattern, pattern, pattern, pattern, pattern, category, category),
        ).fetchall()
        return tuple(product_from_row(r) for r in rows)

    def get_product(self, product_id: str) -> Product | None:
        row = self._conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return product_from_row(row) if row else None

    def variants_for(self, product_id: str) -> tuple[Variant, ...]:
        rows = self._conn.execute(
            "SELECT * FROM variants WHERE product_id = ? ORDER BY rowid", (product_id,)
        ).fetchall()
        return tuple(variant_from_row(r) for r in rows)

    def get_variant(self, sku: str) -> Variant | None:
        row = self._conn.execute("SELECT * FROM variants WHERE sku = ?", (sku,)).fetchone()
        return variant_from_row(row) if row else None

    def set_variant_price(self, sku: str, price_cents: int) -> None:
        self._conn.execute("UPDATE variants SET price_cents = ? WHERE sku = ?", (price_cents, sku))

    # ---- mandates + profiles --------------------------------------------------

    def save_mandate(self, mandate: Mandate) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO mandates VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (mandate.id, mandate.user_id, json.dumps(list(mandate.allowed_categories)), mandate.max_quantity,
             mandate.max_per_order_cents, mandate.budget_cents, mandate.spent_cents,
             mandate.expires_at.isoformat()),
        )

    def get_mandate(self, user_id: str) -> Mandate | None:
        row = self._conn.execute("SELECT * FROM mandates WHERE user_id = ?", (user_id,)).fetchone()
        return mandate_from_row(row) if row else None

    def save_profile(self, user_id: str, profile: PurchaseProfile, now: datetime) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO profiles VALUES (?, ?, ?)",
            (user_id, profile.model_dump_json(), now.isoformat()),
        )

    def get_profile(self, user_id: str) -> PurchaseProfile | None:
        row = self._conn.execute("SELECT profile_json FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
        return PurchaseProfile.model_validate_json(row["profile_json"]) if row else None

    # ---- carts + orders -------------------------------------------------------

    def insert_cart(self, cart: Cart) -> None:
        self._conn.execute(
            "INSERT INTO carts VALUES (?, ?, ?, ?, ?, ?)",
            (cart.id, cart.user_id, dump_lines(cart.lines), cart.price.model_dump_json(), cart.status,
             cart.created_at.isoformat()),
        )

    def get_cart(self, cart_id: str) -> Cart | None:
        row = self._conn.execute("SELECT * FROM carts WHERE id = ?", (cart_id,)).fetchone()
        return cart_from_row(row) if row else None

    def get_order(self, order_id: str) -> Order | None:
        row = self._conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
        return order_from_row(row) if row else None

    def find_order_by_key(self, user_id: str, idempotency_key: str) -> Order | None:
        row = self._conn.execute(
            "SELECT * FROM orders WHERE user_id = ? AND idempotency_key = ?", (user_id, idempotency_key)
        ).fetchone()
        return order_from_row(row) if row else None

    def list_orders(self, limit: int = 50) -> tuple[Order, ...]:
        rows = self._conn.execute("SELECT * FROM orders ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
        return tuple(order_from_row(r) for r in rows)

    def record_order(self, order: Order, mandate: Mandate) -> None:
        """Write an order and its side effects. Call inside `transaction()`."""
        self._conn.execute(
            "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (order.id, order.user_id, order.cart_id, order.idempotency_key, dump_lines(order.lines),
             order.price.model_dump_json(), order.payment_id, order.payment_provider, order.created_at.isoformat()),
        )
        for line in order.lines:
            updated = self._conn.execute(
                "UPDATE variants SET stock = stock - ? WHERE sku = ? AND stock >= ?",
                (line.quantity, line.sku, line.quantity),
            )
            if updated.rowcount != 1:
                raise StockError(f"'{line.name}' ({line.sku}) is out of stock.")
        self._conn.execute(
            "UPDATE mandates SET spent_cents = spent_cents + ? WHERE id = ?", (order.price.total_cents, mandate.id)
        )
        self._conn.execute("UPDATE carts SET status = 'ordered' WHERE id = ?", (order.cart_id,))

    # ---- audit ----------------------------------------------------------------

    def add_audit(self, user_id: str, event: str, details: Mapping[str, Any], now: datetime) -> None:
        self._conn.execute(
            "INSERT INTO audit_events (ts, user_id, event, details_json) VALUES (?, ?, ?, ?)",
            (now.isoformat(), user_id, event, json.dumps(dict(details), default=str)),
        )

    def list_audit(self, limit: int = 100) -> tuple[dict[str, Any], ...]:
        rows = self._conn.execute("SELECT * FROM audit_events ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return tuple(
            {"ts": r["ts"], "user_id": r["user_id"], "event": r["event"], "details": json.loads(r["details_json"])}
            for r in rows
        )
