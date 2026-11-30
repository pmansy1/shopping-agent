"""SQLite connection + schema. One file shared by the MCP server and the web page."""

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    brand TEXT NOT NULL,
    category TEXT NOT NULL,
    description TEXT NOT NULL,
    attributes_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS variants (
    sku TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products(id),
    size TEXT,
    width TEXT,
    color TEXT,
    price_cents INTEGER NOT NULL CHECK (price_cents >= 0),
    stock INTEGER NOT NULL CHECK (stock >= 0)
);
CREATE TABLE IF NOT EXISTS mandates (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE,
    allowed_categories_json TEXT NOT NULL,
    max_quantity INTEGER NOT NULL,
    max_per_order_cents INTEGER NOT NULL,
    budget_cents INTEGER NOT NULL,
    spent_cents INTEGER NOT NULL,
    expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY,
    profile_json TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS carts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    price_json TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    cart_id TEXT NOT NULL UNIQUE,
    idempotency_key TEXT NOT NULL,
    lines_json TEXT NOT NULL,
    price_json TEXT NOT NULL,
    payment_id TEXT NOT NULL,
    payment_provider TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (user_id, idempotency_key)
);
CREATE TABLE IF NOT EXISTS audit_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    user_id TEXT NOT NULL,
    event TEXT NOT NULL,
    details_json TEXT NOT NULL
);
"""


def connect(db_path: Path) -> sqlite3.Connection:
    """Open the store. `check_same_thread=False` because FastAPI serves from a thread pool."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.executescript(SCHEMA)
    return conn
