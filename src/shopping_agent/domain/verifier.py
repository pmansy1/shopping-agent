"""Rule-based verifier: is the cart what the user actually confirmed?

Mandates catch purchases that are NOT ALLOWED. The verifier catches purchases that are
allowed but WRONG (wrong size, width, category or quantity). Spring 2027 adds an LLM verifier.
"""

from collections.abc import Sequence

from shopping_agent.domain.models import CartLine, PurchaseProfile, VerifierDecision

NO_PROFILE = (
    "No confirmed purchase profile. Ask the user to confirm what they want "
    "(category, size, width, quantity) and save it with save_purchase_profile first."
)


def _field_issue(line: CartLine, field: str, wanted: str | None, actual: str | None) -> list[str]:
    if wanted is None or wanted == actual:
        return []
    return [f"'{line.name}' has {field} '{actual}', but the user confirmed {field} '{wanted}'."]


def _attribute_value(line: CartLine, key: str) -> str | None:
    """Variant-level fields (size, width, color) live on the line itself, not in the product attributes."""
    variant_fields = {"size": line.size, "width": line.width, "color": line.color}
    return variant_fields[key] if key in variant_fields else line.attributes.get(key)


def _line_issues(profile: PurchaseProfile, line: CartLine) -> list[str]:
    issues = _field_issue(line, "category", profile.category, line.category)
    issues += _field_issue(line, "size", profile.size, line.size)
    issues += _field_issue(line, "width", profile.width, line.width)
    for key, wanted in profile.required_attributes.items():
        issues += _field_issue(line, key, wanted, _attribute_value(line, key))
    return issues


def verify_cart(profile: PurchaseProfile | None, lines: Sequence[CartLine]) -> VerifierDecision:
    if profile is None:
        return VerifierDecision(passed=False, issues=(NO_PROFILE,))
    if not lines:
        return VerifierDecision(passed=False, issues=("The cart is empty.",))
    issues = [issue for line in lines for issue in _line_issues(profile, line)]
    quantity = sum(line.quantity for line in lines)
    if quantity != profile.quantity:
        issues.append(f"The cart has quantity {quantity}, but the user confirmed quantity {profile.quantity}.")
    return VerifierDecision(passed=not issues, issues=tuple(issues))
