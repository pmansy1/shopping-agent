"""Payment provider interface. The agent never sees card details; the server charges."""

from collections.abc import Mapping
from typing import Protocol

from shopping_agent.domain.models import Frozen


class PaymentError(Exception):
    """A charge failed. The message is safe to show to the user/agent."""


class PaymentResult(Frozen):
    payment_id: str
    provider: str
    status: str


class PaymentProvider(Protocol):
    name: str

    def charge(
        self,
        amount_cents: int,
        currency: str,
        idempotency_key: str,
        description: str,
        metadata: Mapping[str, str],
    ) -> PaymentResult: ...
