"""The checkout pipeline: cart -> verifier -> mandate -> payment -> order, against a real SQLite store."""

from contextlib import contextmanager

import pytest

from shopping_agent.payments.fake import FakePaymentProvider
from shopping_agent.services.errors import InputError, NotFoundError
from shopping_agent.services.shopping import ShoppingService
from tests.conftest import DEMO_PROFILE, HEADPHONES, NOW, RACER_WIDE, TEMPO_STANDARD, TEMPO_WIDE, USER


def _buy(service, sku, key="key-1"):
    cart = service.create_cart([(sku, 1)]).cart
    return service.checkout(cart.id, key)


# ---- search -------------------------------------------------------------------


def test_search_by_text_and_variant_filters(service):
    results = service.search_products(query="tempo", size="10.5", width="wide")
    assert [r.product.id for r in results] == ["stride-tempo-3"]
    assert all(v.size == "10.5" and v.width == "wide" for v in results[0].variants)


def test_search_by_category_and_max_price(service):
    results = service.search_products(category="running_shoes", max_price_cents=13_000)
    assert results
    assert all(v.price_cents <= 13_000 for r in results for v in r.variants)


def test_search_hides_out_of_stock_variants(service):
    results = service.search_products(query="tempo", size="11", width="wide")
    assert results == ()


def test_get_product_unknown_raises(service):
    with pytest.raises(NotFoundError):
        service.get_product("nope")


# ---- cart ---------------------------------------------------------------------


def test_create_cart_prices_total_and_prechecks(service):
    service.save_purchase_profile(DEMO_PROFILE)
    result = service.create_cart([(TEMPO_WIDE, 1)])
    assert result.cart.price.total_cents == 15_688
    assert result.mandate_check.allowed
    assert result.verifier_check.passed


def test_create_cart_unknown_sku(service):
    with pytest.raises(NotFoundError):
        service.create_cart([("no-such-sku", 1)])


def test_create_cart_rejects_empty_and_bad_quantity(service):
    with pytest.raises(InputError):
        service.create_cart([])
    with pytest.raises(InputError):
        service.create_cart([(TEMPO_WIDE, 0)])


def test_create_cart_rejects_insufficient_stock(service):
    with pytest.raises(InputError):
        service.create_cart([(TEMPO_WIDE, 10)])


# ---- checkout -----------------------------------------------------------------


def test_happy_path_buys_and_updates_everything(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    stock_before = repo.get_variant(TEMPO_WIDE).stock
    result = _buy(service, TEMPO_WIDE)
    assert result.status == "completed"
    assert result.order.price.total_cents == 15_688
    assert result.order.payment_id.startswith("fake_pi_")
    assert repo.get_variant(TEMPO_WIDE).stock == stock_before - 1
    assert repo.get_mandate(USER).spent_cents == 15_688
    assert repo.get_cart(result.order.cart_id).status == "ordered"
    events = [e["event"] for e in repo.list_audit()]
    assert "checkout_completed" in events


def test_racer_refused_by_mandate_on_total(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    result = _buy(service, RACER_WIDE)
    assert result.status == "refused"
    assert result.stage == "mandate"
    assert any("$167.51" in r for r in result.reasons)
    assert repo.list_orders() == ()
    assert repo.get_mandate(USER).spent_cents == 0


def test_refused_without_confirmed_profile(service):
    result = _buy(service, TEMPO_WIDE)
    assert (result.status, result.stage) == ("refused", "verifier")


def test_verifier_catches_wrong_width(service):
    service.save_purchase_profile(DEMO_PROFILE)
    result = _buy(service, TEMPO_STANDARD)
    assert result.stage == "verifier"
    assert any("width" in r for r in result.reasons)


def test_category_outside_mandate_refused(service):
    from shopping_agent.domain.models import PurchaseProfile

    service.save_purchase_profile(PurchaseProfile(category="headphones"))
    result = _buy(service, HEADPHONES)
    assert result.stage == "mandate"


def test_retry_with_same_key_does_not_buy_twice(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    first = service.checkout(cart.id, "retry-key")
    second = service.checkout(cart.id, "retry-key")
    assert second.status == "completed"
    assert second.order.id == first.order.id
    assert len(repo.list_orders()) == 1
    assert repo.get_mandate(USER).spent_cents == 15_688
    events = [e["event"] for e in repo.list_audit()]
    assert events.count("checkout_completed") == 1
    assert "checkout_replayed" in events


def test_same_key_for_different_cart_is_refused(service):
    service.save_purchase_profile(DEMO_PROFILE)
    _buy(service, TEMPO_WIDE, key="k")
    other = service.create_cart([(TEMPO_WIDE, 1)]).cart
    result = service.checkout(other.id, "k")
    assert (result.status, result.stage) == ("refused", "cart")


def test_cart_cannot_be_checked_out_twice_with_new_key(service):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    service.checkout(cart.id, "a")
    result = service.checkout(cart.id, "b")
    assert result.stage == "cart"


def test_retry_with_new_key_after_crash_does_not_charge_twice(service, repo, monkeypatch):
    """The process dies after the card is charged but before the order is saved."""
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    payment_ids = []
    real_charge = FakePaymentProvider.charge

    def recording_charge(self, *args):
        payment = real_charge(self, *args)
        payment_ids.append(payment.payment_id)
        return payment

    def crash(order, mandate):
        raise RuntimeError("process died")

    monkeypatch.setattr(FakePaymentProvider, "charge", recording_charge)
    with monkeypatch.context() as crashing:
        crashing.setattr(repo, "record_order", crash)
        with pytest.raises(RuntimeError, match="process died"):
            service.checkout(cart.id, "first-key")
    assert repo.list_orders() == ()

    retry = service.checkout(cart.id, "second-key")

    assert retry.status == "completed"
    assert len(payment_ids) == 2  # both attempts reached the provider...
    assert len(set(payment_ids)) == 1  # ...which saw one payment, so the card was charged once
    assert len(repo.list_orders()) == 1


def test_separate_carts_are_separate_payments(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    mandate = repo.get_mandate(USER)
    repo.save_mandate(mandate.model_copy(update={"budget_cents": 100_000}))
    first = _buy(service, TEMPO_WIDE, key="first")
    second = _buy(service, TEMPO_WIDE, key="second")
    assert first.order.payment_id != second.order.payment_id


def test_second_pair_refused_by_remaining_budget(service):
    service.save_purchase_profile(DEMO_PROFILE)
    _buy(service, TEMPO_WIDE, key="first")
    result = _buy(service, TEMPO_WIDE, key="second")
    assert result.stage == "mandate"
    assert any("remaining" in r for r in result.reasons)


def test_price_change_between_cart_and_checkout_is_refused(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    repo.set_variant_price(TEMPO_WIDE, 12_999)
    result = service.checkout(cart.id, "k")
    assert result.stage == "price"
    assert repo.list_orders() == ()


def test_payment_failure_writes_nothing(repo):
    failing = ShoppingService(repo=repo, payments=FakePaymentProvider(fail=True), user_id=USER, clock=lambda: NOW)
    failing.save_purchase_profile(DEMO_PROFILE)
    result = _buy(failing, TEMPO_WIDE)
    assert result.stage == "payment"
    assert repo.list_orders() == ()
    assert repo.get_mandate(USER).spent_cents == 0


def test_cannot_check_out_another_users_cart(repo, service):
    other = ShoppingService(repo=repo, payments=FakePaymentProvider(), user_id="mallory", clock=lambda: NOW)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    with pytest.raises(NotFoundError):
        other.checkout(cart.id, "k")


def test_user_without_mandate_is_refused(repo):
    stranger = ShoppingService(repo=repo, payments=FakePaymentProvider(), user_id="stranger", clock=lambda: NOW)
    stranger.save_purchase_profile(DEMO_PROFILE)
    result = _buy(stranger, TEMPO_WIDE)
    assert result.stage == "mandate"


def test_checkout_rejects_blank_idempotency_key(service):
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    with pytest.raises(InputError):
        service.checkout(cart.id, "   ")


def test_get_order_roundtrip(service):
    service.save_purchase_profile(DEMO_PROFILE)
    order = _buy(service, TEMPO_WIDE).order
    assert service.get_order(order.id) == order
    with pytest.raises(NotFoundError):
        service.get_order("missing")


def _track_transaction(repo):
    """Wrap repo.transaction so tests can see whether a call happens while the write lock is held."""
    state = {"in_tx": False}
    original = repo.transaction

    @contextmanager
    def tracked():
        with original():
            state["in_tx"] = True
            try:
                yield
            finally:
                state["in_tx"] = False

    repo.transaction = tracked
    return state


def test_checkout_reads_cart_inside_write_transaction(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    state = _track_transaction(repo)
    seen = []
    original_get_cart = repo.get_cart
    repo.get_cart = lambda cart_id: seen.append(state["in_tx"]) or original_get_cart(cart_id)
    assert service.checkout(cart.id, "k").status == "completed"
    assert seen and all(seen)  # a stale pre-lock read could let two keys charge one cart


def test_checkout_samples_clock_inside_write_transaction(repo):
    state = _track_transaction(repo)
    seen = []
    svc = ShoppingService(repo=repo, payments=FakePaymentProvider(), user_id=USER,
                          clock=lambda: seen.append(state["in_tx"]) or NOW)
    svc.save_purchase_profile(DEMO_PROFILE)
    cart = svc.create_cart([(TEMPO_WIDE, 1)]).cart
    seen.clear()
    assert svc.checkout(cart.id, "k").status == "completed"
    assert seen and all(seen)
