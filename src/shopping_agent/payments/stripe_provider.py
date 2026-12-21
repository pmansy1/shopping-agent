"""Stripe TEST-mode payments. Uses Stripe's built-in test card, so no real money moves.

Next step (once the sandbox exists): try a Shared Payment Token whose max_amount equals
the mandate limit, so the payment layer enforces the cap too (see Demo Plan, task 1).
"""

import logging
from collections.abc import Mapping
from typing import Any

import stripe

from shopping_agent.payments.base import PaymentError, PaymentResult

logger = logging.getLogger(__name__)

TEST_PAYMENT_METHOD = "pm_card_visa"


class StripePaymentProvider:
    name = "stripe_test"

    def __init__(self, client: Any) -> None:
        self._client = client

    @classmethod
    def from_api_key(cls, api_key: str) -> "StripePaymentProvider":
        return cls(stripe.StripeClient(api_key))

    def charge(
        self,
        amount_cents: int,
        currency: str,
        idempotency_key: str,
        description: str,
        metadata: Mapping[str, str],
    ) -> PaymentResult:
        params = {
            "amount": amount_cents,
            "currency": currency,
            "payment_method": TEST_PAYMENT_METHOD,
            "confirm": True,
            "automatic_payment_methods": {"enabled": True, "allow_redirects": "never"},
            "description": description,
            "metadata": dict(metadata),
        }
        try:
            intent = self._client.v1.payment_intents.create(
                params=params, options={"idempotency_key": idempotency_key}
            )
        except stripe.CardError as exc:
            # A definite "no": nothing was charged. Stripe replays this answer for the same key (kept for
            # at least 24 hours), so retrying needs a new cart, which gives a new key.
            logger.warning("Stripe declined the card (key=%s): %r", idempotency_key, exc)
            raise PaymentError("The card was declined and nothing was charged. "
                               "To try again, create a new cart.") from exc
        except stripe.StripeError as exc:
            # The outcome may be unknown (a timeout can follow a successful charge), so only the same
            # key is safe to retry.
            logger.error("Stripe charge failed (key=%s): %r", idempotency_key, exc)
            raise PaymentError("Stripe could not confirm the test payment. Retry the same cart; "
                               "a new cart could charge the card twice.") from exc
        if intent.status != "succeeded":
            logger.error("Stripe PaymentIntent %s ended in status %s", intent.id, intent.status)
            raise PaymentError(f"Stripe payment did not succeed (status: {intent.status}).")
        return PaymentResult(payment_id=intent.id, provider=self.name, status=intent.status)
