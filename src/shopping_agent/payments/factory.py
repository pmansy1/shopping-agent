"""Pick the payment provider from settings: Stripe test mode if a test key is set, else fake."""

from shopping_agent.config import Settings
from shopping_agent.payments.base import PaymentProvider
from shopping_agent.payments.fake import FakePaymentProvider
from shopping_agent.payments.stripe_provider import StripePaymentProvider


def build_payment_provider(settings: Settings) -> PaymentProvider:
    if settings.stripe_secret_key:
        return StripePaymentProvider.from_api_key(settings.stripe_secret_key)
    return FakePaymentProvider()
