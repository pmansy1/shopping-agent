"""Shopping service: search, cart and the checkout pipeline.

Checkout order: idempotency -> cart state -> re-price -> verifier -> mandate -> stock -> payment -> order.
Every rule here is deterministic code; nothing depends on what the model says.
"""

import logging
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime

from shopping_agent.config import DEFAULT_CURRENCY
from shopping_agent.domain.mandates import check_mandate
from shopping_agent.domain.models import Cart, CartLine, Mandate, MandateDecision, Order, PurchaseProfile, Variant
from shopping_agent.domain.pricing import compute_price
from shopping_agent.domain.verifier import verify_cart
from shopping_agent.payments.base import PaymentError, PaymentProvider
from shopping_agent.services.errors import InputError, NotFoundError
from shopping_agent.services.results import CartResult, CheckoutResult, ProductMatch
from shopping_agent.store.repository import Repository, StockError

logger = logging.getLogger(__name__)

MAX_CART_ITEMS = 10
MAX_QUANTITY = 10
MAX_TEXT = 200
NO_MANDATE = "No purchase mandate exists for this user, so the agent has no authority to buy."


class ShoppingService:
    def __init__(self, repo: Repository, payments: PaymentProvider, user_id: str,
                 clock: Callable[[], datetime]) -> None:
        self._repo = repo
        self._payments = payments
        self._user_id = user_id
        self._clock = clock

    # ---- read ------------------------------------------------------------------

    def search_products(self, query: str = "", category: str | None = None, size: str | None = None,
                        width: str | None = None, max_price_cents: int | None = None) -> tuple[ProductMatch, ...]:
        if len(query) > MAX_TEXT:
            raise InputError(f"Search text must be at most {MAX_TEXT} characters.")
        if max_price_cents is not None and max_price_cents < 0:
            raise InputError("max_price must not be negative.")

        def keep(v: Variant) -> bool:
            return (v.stock > 0 and (size is None or v.size == size) and (width is None or v.width == width)
                    and (max_price_cents is None or v.price_cents <= max_price_cents))

        matches = (
            ProductMatch(product=p, variants=tuple(v for v in self._repo.variants_for(p.id) if keep(v)))
            for p in self._repo.search_products(query, category)
        )
        return tuple(m for m in matches if m.variants)

    def get_product(self, product_id: str) -> ProductMatch:
        product = self._repo.get_product(product_id)
        if product is None:
            raise NotFoundError(f"No product with id '{product_id}'.")
        return ProductMatch(product=product, variants=self._repo.variants_for(product_id))

    def get_mandate(self) -> Mandate:
        mandate = self._repo.get_mandate(self._user_id)
        if mandate is None:
            raise NotFoundError(NO_MANDATE)
        return mandate

    def get_order(self, order_id: str) -> Order:
        order = self._repo.get_order(order_id)
        if order is None or order.user_id != self._user_id:
            raise NotFoundError(f"No order with id '{order_id}'.")
        return order

    # ---- write -----------------------------------------------------------------

    def save_purchase_profile(self, profile: PurchaseProfile) -> PurchaseProfile:
        now = self._clock()
        self._repo.save_profile(self._user_id, profile, now)
        self._repo.add_audit(self._user_id, "profile_saved", profile.model_dump(mode="json"), now)
        return profile

    def create_cart(self, items: Sequence[tuple[str, int]]) -> CartResult:
        lines = self._build_lines(items)
        now = self._clock()
        cart = Cart(id=f"cart_{uuid.uuid4().hex[:12]}", user_id=self._user_id, lines=lines,
                    price=compute_price(lines), status="open", created_at=now)
        self._repo.insert_cart(cart)
        mandate_check = self._mandate_decision(lines, cart, now)
        verifier_check = verify_cart(self._repo.get_profile(self._user_id), lines)
        self._repo.add_audit(self._user_id, "cart_created", {
            "cart_id": cart.id, "total_cents": cart.price.total_cents,
            "mandate_ok": mandate_check.allowed, "verifier_ok": verifier_check.passed}, now)
        return CartResult(cart=cart, mandate_check=mandate_check, verifier_check=verifier_check)

    def checkout(self, cart_id: str, idempotency_key: str) -> CheckoutResult:
        key = idempotency_key.strip()
        if not key or len(key) > MAX_TEXT:
            raise InputError("idempotency_key must be a non-empty string (at most 200 characters).")
        try:
            with self._repo.transaction():
                # Read the cart and the clock only once the write lock is held, so a concurrent
                # checkout cannot act on a stale "open" cart or an earlier mandate timestamp.
                cart = self._owned_cart(cart_id)
                now = self._clock()
                result = self._checkout_locked(cart, key, now)
        except StockError as exc:
            logger.error("Stock changed after payment for cart %s; payment needs a refund", cart.id)
            result = CheckoutResult.refused("stock", str(exc))
        self._audit_checkout(cart, key, result, now)
        return result

    # ---- internals -------------------------------------------------------------

    def _owned_cart(self, cart_id: str) -> Cart:
        cart = self._repo.get_cart(cart_id)
        if cart is None or cart.user_id != self._user_id:
            raise NotFoundError(f"No cart with id '{cart_id}'.")
        return cart

    def _build_lines(self, items: Sequence[tuple[str, int]]) -> tuple[CartLine, ...]:
        if not items or len(items) > MAX_CART_ITEMS:
            raise InputError(f"A cart needs between 1 and {MAX_CART_ITEMS} items.")
        skus = [sku for sku, _ in items]
        if len(set(skus)) != len(skus):
            raise InputError("Each SKU may appear only once; use quantity instead.")
        return tuple(self._build_line(sku, qty) for sku, qty in items)

    def _build_line(self, sku: str, quantity: int) -> CartLine:
        if not 1 <= quantity <= MAX_QUANTITY:
            raise InputError(f"Quantity must be between 1 and {MAX_QUANTITY}.")
        variant = self._repo.get_variant(sku)
        product = self._repo.get_product(variant.product_id) if variant else None
        if variant is None or product is None:
            raise NotFoundError(f"No product variant with SKU '{sku}'. Use search_products to find SKUs.")
        if variant.stock < quantity:
            raise InputError(f"Only {variant.stock} of '{product.name}' ({sku}) in stock.")
        return CartLine(sku=sku, product_id=product.id, name=product.name, category=product.category,
                        size=variant.size, width=variant.width, color=variant.color,
                        unit_price_cents=variant.price_cents, quantity=quantity, attributes=product.attributes)

    def _mandate_decision(self, lines: tuple[CartLine, ...], cart: Cart, now: datetime) -> MandateDecision:
        mandate = self._repo.get_mandate(self._user_id)
        if mandate is None:
            return MandateDecision(allowed=False, reasons=(NO_MANDATE,))
        return check_mandate(mandate, lines, cart.price, now)

    def _reprice(self, cart: Cart) -> tuple[CartLine, ...] | None:
        variants = [self._repo.get_variant(line.sku) for line in cart.lines]
        if any(v is None for v in variants):
            return None
        return tuple(line.model_copy(update={"unit_price_cents": v.price_cents})
                     for line, v in zip(cart.lines, variants, strict=True))

    def _checkout_locked(self, cart: Cart, key: str, now: datetime) -> CheckoutResult:
        existing = self._repo.find_order_by_key(self._user_id, key)
        if existing is not None:
            if existing.cart_id == cart.id:
                return CheckoutResult.completed(existing, replayed=True)
            return CheckoutResult.refused("cart", "This idempotency_key was already used for a different cart.")
        if cart.status != "open":
            return CheckoutResult.refused("cart", "This cart was already checked out.")

        lines = self._reprice(cart)
        if lines is None:
            return CheckoutResult.refused("cart", "An item in this cart no longer exists.")
        price = compute_price(lines)
        if price.total_cents != cart.price.total_cents:
            return CheckoutResult.refused("price", "The price changed since the cart was created. "
                                                   "Create a new cart and confirm the new total with the user.")

        verdict = verify_cart(self._repo.get_profile(self._user_id), lines)
        if not verdict.passed:
            return CheckoutResult.refused("verifier", *verdict.issues)

        mandate = self._repo.get_mandate(self._user_id)
        if mandate is None:
            return CheckoutResult.refused("mandate", NO_MANDATE)
        decision = check_mandate(mandate, lines, price, now)
        if not decision.allowed:
            return CheckoutResult.refused("mandate", *decision.reasons)

        short = [line for line in lines if (self._repo.get_variant(line.sku).stock < line.quantity)]
        if short:
            return CheckoutResult.refused("stock", *(f"'{line.name}' is out of stock." for line in short))

        return self._pay_and_record(cart, lines, price, mandate, key, now)

    def _pay_and_record(self, cart, lines, price, mandate, key, now) -> CheckoutResult:
        description = ", ".join(f"{line.quantity}x {line.name}" for line in lines)
        # Key the payment on the cart alone. A cart can become only one order, so it must map to only one
        # payment. The agent picks `key`; if it were included, a retry after a crash could charge again.
        try:
            payment = self._payments.charge(price.total_cents, DEFAULT_CURRENCY, f"checkout-{cart.id}",
                                            description, {"cart_id": cart.id, "user_id": self._user_id})
        except PaymentError as exc:
            return CheckoutResult.refused("payment", str(exc))
        order = Order(id=f"ord_{uuid.uuid4().hex[:12]}", user_id=self._user_id, cart_id=cart.id,
                      idempotency_key=key, lines=lines, price=price, payment_id=payment.payment_id,
                      payment_provider=payment.provider, created_at=now)
        self._repo.record_order(order, mandate)
        return CheckoutResult.completed(order)

    def _audit_checkout(self, cart: Cart, key: str, result: CheckoutResult, now: datetime) -> None:
        if result.status == "refused":
            event = "checkout_refused"
        else:
            event = "checkout_replayed" if result.replayed else "checkout_completed"
        self._repo.add_audit(self._user_id, event, {
            "cart_id": cart.id, "idempotency_key": key, "stage": result.stage, "reasons": list(result.reasons),
            "order_id": result.order.id if result.order else None, "replayed": result.replayed}, now)
