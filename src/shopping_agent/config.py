"""Configuration: constants and environment-driven settings. No secrets in code."""

import os
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TAX_RATE_BP = 635  # 6.35% (Connecticut sales tax), in basis points
DEFAULT_SHIPPING_CENTS = 800  # flat $8.00 per order
DEFAULT_CURRENCY = "usd"

DEMO_USER_ID = "demo-user"
DEMO_MANDATE_DAYS = 21
DEMO_MANDATE_LIMIT_CENTS = 16_000  # $160.00 total, including tax + shipping

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "shop.db"
DEFAULT_PERSONA = "road_half"


class ConfigError(ValueError):
    """Raised when configuration is missing or unsafe."""


@dataclass(frozen=True)
class Settings:
    db_path: Path
    user_id: str
    persona: str
    stripe_secret_key: str | None

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Settings":
        source = os.environ if env is None else env
        key = source.get("STRIPE_SECRET_KEY") or None
        if key is not None and not key.startswith("sk_test_"):
            raise ConfigError("STRIPE_SECRET_KEY must be a TEST key (sk_test_...). Live keys are refused.")
        return cls(
            db_path=Path(source.get("SHOPAGENT_DB", str(DEFAULT_DB_PATH))),
            user_id=source.get("SHOPAGENT_USER", DEMO_USER_ID),
            persona=source.get("SHOPAGENT_PERSONA", DEFAULT_PERSONA),
            stripe_secret_key=key,
        )
