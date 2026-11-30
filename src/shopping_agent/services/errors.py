"""Service-level errors. Messages are safe to show to the agent and the user."""


class ServiceError(Exception):
    """Base class for expected, user-facing failures."""


class NotFoundError(ServiceError):
    """The requested product, cart, order or mandate does not exist (for this user)."""


class InputError(ServiceError):
    """The request was malformed or cannot be satisfied (bad quantity, no stock...)."""
