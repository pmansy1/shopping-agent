"""The store's web page: what the audience watches while the agent shops."""

from fastapi.testclient import TestClient

from shopping_agent.web.app import create_app
from tests.conftest import DEMO_PROFILE, TEMPO_WIDE


def _client(repo):
    return TestClient(create_app(repo))


def test_orders_page_shows_new_order(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([(TEMPO_WIDE, 1)]).cart
    service.checkout(cart.id, "k")
    page = _client(repo).get("/")
    assert page.status_code == 200
    assert "Stride Labs Tempo 3" in page.text
    assert "$156.88" in page.text


def test_orders_page_shows_refusals(service, repo):
    service.save_purchase_profile(DEMO_PROFILE)
    cart = service.create_cart([("stride-vapor-carbon-10.5-wide-orange", 1)]).cart
    service.checkout(cart.id, "k")
    assert "refused" in _client(repo).get("/").text.lower()


def test_page_escapes_html(service, repo):
    repo.add_audit("demo-user", "<script>alert(1)</script>", {}, __import__("datetime").datetime.now())
    text = _client(repo).get("/").text
    assert "<script>alert(1)</script>" not in text
    assert "&lt;script&gt;" in text


def test_json_endpoints(repo):
    client = _client(repo)
    assert client.get("/api/health").json() == {"success": True, "data": {"status": "ok"}, "error": None}
    products = client.get("/api/products").json()
    assert products["success"] and len(products["data"]) >= 10
    mandate = client.get("/api/mandate").json()
    assert mandate["data"]["remaining_cents"] == 16_000
    assert client.get("/api/orders").json()["data"] == []
    assert client.get("/api/audit").json()["success"]


def test_mandate_endpoint_404_for_unknown_user(repo):
    client = TestClient(create_app(repo, user_id="nobody"))
    response = client.get("/api/mandate")
    assert response.status_code == 404
    assert response.json()["success"] is False
