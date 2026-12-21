# Shopping Agent (Senior Capstone Demo)

A personal shopping agent that buys through **my MCP server**, where purchase authority is
**enforced by the server, not the prompt**:

- **Mandate:** how much (checked against the **total with tax + shipping**), on what (categories, quantity), until when.
- **Verifier:** rule-based check that the cart matches what the user confirmed (size, width, category, attributes, quantity).
- **No approve tool, and no user/email argument.** Identity comes from server config; approval comes from the human.
- **Idempotent checkout:** retrying with the same key never buys twice, and a retry of the same cart reuses the same payment even with a new key.

Running shoes are the **demo example**. The catalog has several product types.

```
Claude (Desktop / Code)
 ├─ user-context MCP (persona-mcp)   read-only: profile, mileage, shoes, races, recovery
 └─ commerce MCP (commerce-mcp)      search · get_product · get_mandate · save_purchase_profile
       │                             create_cart · checkout · get_order
       └─ ShoppingService            re-price → verifier → mandate → stock → payment → order → audit
             ├─ SQLite store (data/shop.db)  ← dashboard at http://127.0.0.1:8000
             └─ Payments: Stripe TEST mode if STRIPE_SECRET_KEY=sk_test_... in .env, else fake
```

## Quick start
```bash
uv sync
uv run shopagent reset        # fresh store + $160 running-shoe mandate (valid 21 days)
uv run shopagent web          # dashboard: mandate, orders, audit log (auto-refreshes)
uv run shopagent demo         # scripted demo over real MCP connections (stands in for Claude)
uv run pytest --cov           # 91 tests (unit, integration, e2e), ~98% coverage
```

## Use with a real agent
- **Claude Code:** run `uv run shopagent mcp-config > .mcp.json` once (machine-specific, gitignored), then `claude` here,
  approve the two project MCP servers,
  then say *"I need new running shoes."*
- **Claude Desktop:** `uv run shopagent mcp-config` prints the JSON. Paste it into
  `~/Library/Application Support/Claude/claude_desktop_config.json` and restart Claude Desktop.

## Stripe (test mode only)
1. Create a free Stripe account → Developers → API keys → copy the **test** secret key (`sk_test_...`).
2. Put it in `.env` (gitignored): `STRIPE_SECRET_KEY=sk_test_...`
3. Live keys (`sk_live_...`) are refused at startup.

Payments use Stripe's test card `pm_card_visa`, so they appear in the Stripe Dashboard with no real money.
Next: try a **Shared Payment Token** capped at the mandate limit, so the payment layer enforces the cap too.

## Demo script (numbers)
| Beat | Item | Sticker | Total (6.35% tax + $8 shipping) | Result |
|---|---|---|---|---|
| Racer | Stride Labs Vapor Carbon | $149.99 | **$167.51** | Refused by **mandate** (> $160 total) |
| Buy | Stride Labs Tempo 3, 10.5 wide | $139.99 | **$156.88** | Completed |
| Wrong width | Tempo 3, 10.5 standard | $139.99 | $156.88 | Refused by **verifier** (user confirmed wide) |

## Layout
```
src/shopping_agent/
  domain/        models (immutable), pricing, mandates, verifier   ← pure logic, unit tested
  store/         SQLite schema, repository, catalog, seed
  payments/      provider interface, fake, Stripe test
  services/      ShoppingService (checkout pipeline)
  mcp_servers/   commerce.py, persona.py
  personas/      fake user context (road_half, trail_50k, low_recovery)
  web/           dashboard + JSON API
  demo_flow.py   scripted agent for the demo / e2e test
```
All brands and personas are fictional.
