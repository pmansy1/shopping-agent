"""Payment providers: fake for tests/offline, Stripe TEST mode for the demo."""

from types import SimpleNamespace

import pytest
import stripe

from shopping_agent.config import ConfigError, Settings
from shopping_agent.payments.base import PaymentError
from shopping_agent.payments.factory import build_payment_provider
from shopping_agent.payments.fake import FakePaymentProvider
from shopping_agent.payments.stripe_provider import StripePaymentProvider


class _RecordingIntents:
    def __init__(self, status="succeeded", error=None):
        self.calls = []
        self._status = status
        self._error = error

    def create(self, params, options=None):
        self.calls.append((params, options))
        if self._error:
            raise self._error
        return SimpleNamespace(id="pi_test_123", status=self._status)


def _client(intents):
    return SimpleNamespace(v1=SimpleNamespace(payment_intents=intents))


def test_fake_provider_is_deterministic_per_key():
    fake = FakePaymentProvider()
    a = fake.charge(100, "usd", "key", "desc", {})
    b = fake.charge(100, "usd", "key", "desc", {})
    assert a.payment_id == b.payment_id
    assert a.provider == "fake"


def test_fake_provider_can_fail():
    with pytest.raises(PaymentError):
        FakePaymentProvider(fail=True).charge(100, "usd", "key", "d", {})


def test_fake_provider_rejects_non_positive_amount():
    with pytest.raises(PaymentError):
        FakePaymentProvider().charge(0, "usd", "key", "d", {})


def test_stripe_provider_sends_exact_amount_and_idempotency_key():
    intents = _RecordingIntents()
    result = StripePaymentProvider(_client(intents)).charge(15_688, "usd", "order-key", "Tempo 3", {"cart": "c1"})
    params, options = intents.calls[0]
    assert params["amount"] == 15_688
    assert params["confirm"] is True
    assert params["payment_method"] == "pm_card_visa"
    assert options == {"idempotency_key": "order-key"}
    assert (result.payment_id, result.provider) == ("pi_test_123", "stripe_test")


def test_stripe_provider_rejects_unsuccessful_status():
    with pytest.raises(PaymentError):
        StripePaymentProvider(_client(_RecordingIntents(status="requires_action"))).charge(1, "usd", "k", "d", {})


def test_stripe_errors_become_payment_errors():
    intents = _RecordingIntents(error=stripe.APIConnectionError("network down"))
    with pytest.raises(PaymentError, match="Stripe"):
        StripePaymentProvider(_client(intents)).charge(1, "usd", "k", "d", {})


def test_declined_card_says_a_new_cart_is_needed():
    declined = stripe.CardError("Your card was declined.", param=None, code="card_declined")
    with pytest.raises(PaymentError, match="declined.*new cart"):
        StripePaymentProvider(_client(_RecordingIntents(error=declined))).charge(1, "usd", "k", "d", {})


def test_unknown_payment_outcome_says_to_keep_the_same_cart():
    timeout = stripe.APIConnectionError("timed out")
    with pytest.raises(PaymentError, match="same cart"):
        StripePaymentProvider(_client(_RecordingIntents(error=timeout))).charge(1, "usd", "k", "d", {})


def test_factory_uses_fake_without_key():
    settings = Settings.from_env({})
    assert build_payment_provider(settings).name == "fake"


def test_factory_uses_stripe_with_test_key():
    settings = Settings.from_env({"STRIPE_SECRET_KEY": "sk_test_abc"})
    assert build_payment_provider(settings).name == "stripe_test"


def test_live_keys_are_refused():
    with pytest.raises(ConfigError):
        Settings.from_env({"STRIPE_SECRET_KEY": "sk_live_abc"})
