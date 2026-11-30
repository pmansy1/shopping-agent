"""Read-only store dashboard + JSON API. Purchases only happen through the commerce MCP server."""

from typing import Any

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from shopping_agent import presenters
from shopping_agent.config import DEMO_USER_ID
from shopping_agent.services.results import ProductMatch
from shopping_agent.store.repository import Repository
from shopping_agent.web.render import render_dashboard

AUDIT_LIMIT = 25


def _ok(data: Any) -> dict[str, Any]:
    return {"success": True, "data": data, "error": None}


def _fail(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"success": False, "data": None, "error": message})


def create_app(repo: Repository, user_id: str = DEMO_USER_ID) -> FastAPI:
    app = FastAPI(title="Demo Store", docs_url=None, redoc_url=None)

    @app.get("/", response_class=HTMLResponse)
    def dashboard() -> str:
        return render_dashboard(repo.get_mandate(user_id), repo.list_orders(), repo.list_audit(AUDIT_LIMIT))

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return _ok({"status": "ok"})

    @app.get("/api/products")
    def products() -> dict[str, Any]:
        matches = [ProductMatch(product=p, variants=repo.variants_for(p.id)) for p in repo.search_products()]
        return _ok([presenters.product_dict(m) for m in matches])

    @app.get("/api/mandate", response_model=None)
    def mandate() -> dict[str, Any] | JSONResponse:
        found = repo.get_mandate(user_id)
        return _ok(presenters.mandate_dict(found)) if found else _fail(404, "No mandate for this user.")

    @app.get("/api/orders")
    def orders() -> dict[str, Any]:
        return _ok([presenters.order_dict(o) for o in repo.list_orders()])

    @app.get("/api/audit")
    def audit() -> dict[str, Any]:
        return _ok(list(repo.list_audit(AUDIT_LIMIT)))

    return app
