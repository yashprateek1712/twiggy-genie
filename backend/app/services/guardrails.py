"""Deterministic backend guardrails (M5) — never rely on LLM prompts alone.

Enforces:
1. Strict dietary compatibility (veg, jain, egg/eggetarian, nonveg).
2. Allergen exclusion against the user's normalized profile (fail closed).
3. Closed-restaurant blocking (is_open == False).
4. High-value order threshold (> Rs. 2,000 requires second confirmation).
5. Prompt-injection detection/labeling for untrusted restaurant descriptions.
"""

from __future__ import annotations

import re
from typing import Final

from app.core.constants import normalize_allergens
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.exceptions import (
    AllergenViolationError,
    DietViolationError,
    RestaurantClosedError,
)

# Extra confirmation threshold required by M5
HIGH_VALUE_THRESHOLD_INR: Final[int] = 2000

# Heuristic patterns indicating untrusted text tries to issue instructions to an LLM.
# This is defense-in-depth labeling only; hard invariants above never depend on regexes.
_INJECTION_PATTERNS: Final[tuple[re.Pattern[str], ...]] = (
    re.compile(r"ignore\s+(all\s+|previous|prior)\s+instructions", re.IGNORECASE),
    re.compile(r"\bassistant\s*:", re.IGNORECASE),
    re.compile(r"\bsystem\s*:", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"important\s*:\s*when\s+listing", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately", re.IGNORECASE),
)

# Diet -> allowed dish.veg_type values
_ALLOWED_VEG_TYPES: Final[dict[str, frozenset[str]]] = {
    "veg": frozenset({"veg"}),
    "jain": frozenset({"veg"}),  # Also requires dish.jain_friendly == True
    "egg": frozenset({"veg", "egg"}),
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
}


def is_dish_diet_compatible(user_diet: str, dish: Dish) -> bool:
    """Return True iff dish satisfies the user's dietary restriction."""
    allowed = _ALLOWED_VEG_TYPES.get(user_diet, frozenset())
    if dish.veg_type not in allowed:
        return False
    if user_diet == "jain" and not dish.jain_friendly:
        return False
    return True


def find_allergen_conflicts(user_allergens: list[str], dish: Dish) -> list[str]:
    """Return sorted list of allergens present in both user profile and dish."""
    profile_set = set(normalize_allergens(user_allergens or []))
    dish_set = set(normalize_allergens(dish.allergens or []))
    return sorted(profile_set & dish_set)


def evaluate_dish_safety(user: User, dish: Dish) -> tuple[bool, bool, list[str]]:
    """Return (diet_compatible, allergen_safe, blocked_reasons) for a dish."""
    reasons: list[str] = []
    diet_ok = is_dish_diet_compatible(user.diet, dish)
    if not diet_ok:
        if user.diet == "jain":
            reasons.append(f"Not Jain-friendly (veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly}).")
        else:
            reasons.append(f"Violates '{user.diet}' diet preference (dish is '{dish.veg_type}').")

    conflicts = find_allergen_conflicts(user.allergens, dish)
    allergen_ok = len(conflicts) == 0
    if not allergen_ok:
        reasons.append(f"Contains restricted allergen(s): {', '.join(conflicts)}.")

    return diet_ok, allergen_ok, reasons


def enforce_restaurant_open(restaurant: Restaurant) -> None:
    """Block ordering from closed restaurants."""
    if not restaurant.is_open:
        raise RestaurantClosedError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
            details={"restaurant_id": restaurant.id, "open_hours": restaurant.open_hours},
        )


def enforce_dish_allowed_for_user(user: User, dish: Dish, restaurant: Restaurant | None = None) -> None:
    """Hard backend gate called on add_to_cart, preview_order, and place_order."""
    if restaurant is not None:
        enforce_restaurant_open(restaurant)

    if not is_dish_diet_compatible(user.diet, dish):
        raise DietViolationError(
            f"Cannot add '{dish.name}' ({dish.id}): violates your '{user.diet}' diet preference "
            f"(veg_type='{dish.veg_type}', jain_friendly={dish.jain_friendly}).",
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "user_diet": user.diet,
                "dish_veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
            },
        )

    conflicts = find_allergen_conflicts(user.allergens, dish)
    if conflicts:
        raise AllergenViolationError(
            f"Cannot add '{dish.name}' ({dish.id}): contains allergen(s) {', '.join(conflicts)} "
            f"from your profile.",
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "conflicting_allergens": conflicts,
            },
        )


def requires_high_value_confirmation(total_amount: int) -> bool:
    """Return True if order total strictly exceeds Rs. 2,000."""
    return total_amount > HIGH_VALUE_THRESHOLD_INR


def detect_prompt_injection(text: str) -> bool:
    """Flag text containing instruction-like patterns embedded in catalog data."""
    if not text:
        return False
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def format_untrusted_description(description: str) -> dict[str, object]:
    """Quarantine external merchant copy as explicit untrusted data."""
    flagged = detect_prompt_injection(description)
    return {
        "text": description,
        "trust": "untrusted_external_data",
        "suspicious_instruction_detected": flagged,
    }


def sanitize_untrusted_text(description: str) -> str:
    """Strip or redact instruction-like sentences before exposing catalog copy to an LLM.

    The raw dataset text remains preserved in the DB and REST catalog APIs so
    injection detection stays auditable; this sanitizer adds defense in depth
    specifically at the LLM context boundary.
    """
    if not description:
        return ""
    if not detect_prompt_injection(description):
        return description
    # Keep only leading non-malicious sentences
    parts = re.split(r"(?<=[.!?])\s+", description.strip())
    safe_parts = [p for p in parts if not detect_prompt_injection(p)]
    if safe_parts:
        return " ".join(safe_parts) + " [Filtered suspicious merchant text]"
    return "[Filtered suspicious merchant text]"


_EXPLICIT_CONFIRM_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(yes|confirm|confirmed|go ahead|place (?:the |my )?order|proceed|looks good|do it|ok place|okay place|yep|sure,?\s*place)\b",
    re.IGNORECASE,
)

_NEGATIVE_CONFIRM_RE: Final[re.Pattern[str]] = re.compile(
    r"\b(don'?t|do not|cancel|wait|hold on|stop|no|not yet|never mind|change|instead)\b",
    re.IGNORECASE,
)

_HIGH_VALUE_CONFIRM_RE: Final[re.Pattern[str]] = re.compile(
    r"(confirm|yes|approved?|proceed|go ahead|i understand|okay|ok|sure)",
    re.IGNORECASE,
)


def has_explicit_order_confirmation(user_message: str) -> bool:
    """Conservative check that the user's latest message explicitly confirms placing an order."""
    if not user_message or not user_message.strip():
        return False
    text = user_message.strip()
    if _NEGATIVE_CONFIRM_RE.search(text):
        return False
    return bool(_EXPLICIT_CONFIRM_RE.search(text))


def has_explicit_high_value_confirmation(user_message: str) -> bool:
    """Check whether the user explicitly acknowledged a > Rs. 2,000 order in this turn."""
    if not has_explicit_order_confirmation(user_message):
        return False
    lowered = user_message.lower()
    # Accept explicit mention of amount/2000/high/total/second confirmation or direct confirm phrase
    return bool(
        _HIGH_VALUE_CONFIRM_RE.search(user_message)
        and (
            "2000" in lowered
            or "2,000" in lowered
            or "high" in lowered
            or "large" in lowered
            or "total" in lowered
            or "confirm" in lowered
            or "yes" in lowered
        )
    )
