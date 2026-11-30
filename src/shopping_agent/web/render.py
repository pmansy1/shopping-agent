"""Server-rendered HTML for the store dashboard. Every dynamic value goes through html.escape."""

from datetime import datetime
from html import escape
from typing import Any

from shopping_agent.domain.models import Mandate, Order
from shopping_agent.domain.pricing import format_cents

REFRESH_SECONDS = 3

STYLE = """
:root { --bg:#f7f7f5; --card:#fff; --ink:#1d1d1f; --muted:#6b6b70; --ok:#1a7f37; --bad:#c62828; --line:#e3e3e0; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#141416; --card:#1e1e21; --ink:#ececf0; --muted:#9a9aa2; --ok:#4ac26b; --bad:#ff6b6b; --line:#2c2c30; }
}
* { box-sizing:border-box; }
body { margin:0; padding:24px 16px; background:var(--bg); color:var(--ink);
       font:16px/1.45 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; }
main { max-width:960px; margin:0 auto; display:grid; gap:16px; }
section { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 20px; }
h1 { margin:0; font-size:22px; } h2 { margin:0 0 8px; font-size:15px; color:var(--muted);
     text-transform:uppercase; letter-spacing:.04em; }
.stats { display:flex; flex-wrap:wrap; gap:24px; } .stat b { display:block; font-size:22px; }
table { width:100%; border-collapse:collapse; font-size:14px; }
td, th { text-align:left; padding:6px 8px; border-top:1px solid var(--line); vertical-align:top; }
.ok { color:var(--ok); font-weight:600; } .bad { color:var(--bad); font-weight:600; }
.muted { color:var(--muted); font-size:13px; }
"""


def _mandate_section(mandate: Mandate | None) -> str:
    if mandate is None:
        return "<section><h2>Mandate</h2><p class='bad'>No mandate: the agent cannot buy anything.</p></section>"
    stats = [
        ("Limit (total incl. tax + shipping)", format_cents(mandate.max_per_order_cents)),
        ("Spent", format_cents(mandate.spent_cents)),
        ("Remaining", format_cents(mandate.remaining_cents)),
        ("Categories", ", ".join(mandate.allowed_categories)),
        ("Expires", f"{mandate.expires_at:%b %d, %Y}"),
    ]
    items = "".join(f"<div class='stat'><span class='muted'>{escape(k)}</span><b>{escape(v)}</b></div>" for k, v in stats)
    return f"<section><h2>Mandate</h2><div class='stats'>{items}</div></section>"


def _orders_section(orders: tuple[Order, ...]) -> str:
    if not orders:
        return "<section><h2>Orders</h2><p class='muted'>No orders yet.</p></section>"
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td class='ok'>{}</td><td class='muted'>{}</td></tr>".format(
            escape(f"{o.created_at.astimezone():%H:%M:%S}"),
            escape(", ".join(f"{line.quantity}x {line.name}" for line in o.lines)),
            escape(", ".join(f"size {line.size or '-'} / {line.width or '-'}" for line in o.lines)),
            escape(format_cents(o.price.total_cents)),
            escape(f"{o.payment_provider}: {o.payment_id}"),
        )
        for o in orders
    )
    head = "<tr><th>Time</th><th>Item</th><th>Variant</th><th>Total</th><th>Payment</th></tr>"
    return f"<section><h2>Orders</h2><table>{head}{rows}</table></section>"


def _event_summary(details: dict[str, Any]) -> str:
    if details.get("reasons"):
        return f"[{details.get('stage')}] " + " ".join(str(r) for r in details["reasons"])
    keys = ("order_id", "cart_id", "total_cents", "category", "size", "width")
    return ", ".join(f"{k}={details[k]}" for k in keys if details.get(k) is not None)


def _local_time(iso_ts: str) -> str:
    try:
        return f"{datetime.fromisoformat(iso_ts).astimezone():%H:%M:%S}"
    except ValueError:
        return iso_ts


def _audit_section(events: tuple[dict[str, Any], ...]) -> str:
    def css(event: str) -> str:
        return "bad" if "refused" in event else "ok" if "completed" in event else ""

    rows = "".join(
        "<tr><td class='muted'>{}</td><td class='{}'>{}</td><td>{}</td></tr>".format(
            escape(_local_time(str(e["ts"]))), css(str(e["event"])), escape(str(e["event"])),
            escape(_event_summary(e["details"])),
        )
        for e in events
    )
    return f"<section><h2>Audit log (what the agent did)</h2><table>{rows}</table></section>"


def render_dashboard(mandate: Mandate | None, orders: tuple[Order, ...], events: tuple[dict[str, Any], ...]) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="{REFRESH_SECONDS}">
<title>Demo Store</title><style>{STYLE}</style></head>
<body><main>
<header><h1>Demo Store</h1><p class="muted">Orders placed by the shopping agent. Refreshes every
{REFRESH_SECONDS}s. Test mode only, no real money.</p></header>
{_mandate_section(mandate)}
{_orders_section(orders)}
{_audit_section(events)}
</main></body></html>"""
