"""Load and validate persona files (fake user context, same shape real APIs would provide)."""

import json
import re
from importlib import resources

from pydantic import Field, ValidationError

from shopping_agent.domain.models import Frozen

PERSONA_NAMES = ("road_half", "trail_50k", "low_recovery")
_SAFE_NAME = re.compile(r"^[a-z0-9_]+$")


class PersonaError(ValueError):
    """Unknown, unsafe or invalid persona."""


class WeekSummary(Frozen):
    week_start: str
    miles: float = Field(ge=0)
    runs: int = Field(ge=0)
    long_run_miles: float = Field(ge=0)


class ShoeGear(Frozen):
    name: str
    distance_miles: float = Field(ge=0)
    added: str
    primary: bool


class Event(Frozen):
    name: str
    date: str
    distance: str
    surface: str
    source: str


class Recovery(Frozen):
    status: str
    notes: str


class Persona(Frozen):
    name: str = Field(min_length=1)
    description: str
    shoe_size: str
    shoe_width: str
    preferences: dict[str, str]
    weekly_mileage: tuple[WeekSummary, ...] = Field(min_length=1)
    gear: tuple[ShoeGear, ...]
    events: tuple[Event, ...]
    recovery: Recovery


def load_persona(name: str) -> Persona:
    if not _SAFE_NAME.match(name or "") or name not in PERSONA_NAMES:
        raise PersonaError(f"Unknown persona '{name}'. Choose one of: {', '.join(PERSONA_NAMES)}.")
    raw = resources.files("shopping_agent.personas").joinpath("data", f"{name}.json").read_text()
    try:
        return Persona.model_validate(json.loads(raw))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise PersonaError(f"Persona file '{name}' is invalid: {exc}") from exc
