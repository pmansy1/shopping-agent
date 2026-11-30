"""Offline payment provider for tests and for running without a Stripe account."""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass

from shopping_agent.payments.base import PaymentError, PaymentResult


@dataclass(frozen=True)
class FakePaymentProvider:
    fail: bool = False
    name: str = "fake"

    def charge(
        self,
        amount_cents: int,
        currency: str,
        idempotency_key: str,
        description: str,
        metadata: Mapping[str, str],
    ) -> PaymentResult:
        if amount_cents <= 0:
            raise PaymentError("Payment amount must be positive.")
        if self.fail:
            raise PaymentError("The (fake) card was declined.")
        digest = hashlib.sha256(idempotency_key.encode()).hexdigest()[:16]
        return PaymentResult(payment_id=f"fake_pi_{digest}", provider=self.name, status="succeeded")
