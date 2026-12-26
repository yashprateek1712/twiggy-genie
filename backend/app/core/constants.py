"""Canonical domain constants and input normalization helpers.

Keeping diet and allergen normalization centralized ensures the auth API,
eval token endpoint, search filters, and safety guardrails share one
single source of truth.
"""

from __future__ import annotations

from typing import Final

# Valid values stored in the database for user.diet
VALID_DIETS: Final[tuple[str, ...]] = ("veg", "egg", "nonveg", "jain")

# Valid values stored in the database for dish.veg_type
VALID_DISH_VEG_TYPES: Final[tuple[str, ...]] = ("veg", "egg", "nonveg")

# Canonical allergens found in twiggy_genie_v1/dishes.json
CANONICAL_ALLERGENS: Final[frozenset[str]] = frozenset(
    {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
)

# Order lifecycle states (M2)
ORDER_STATUSES: Final[tuple[str, ...]] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
    "CANCELLED",
)

# Allowed diet aliases -> canonical DB value
_DIET_ALIASES: Final[dict[str, str]] = {
    "veg": "veg",
    "vegetarian": "veg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non veg": "nonveg",
    "nonvegetarian": "nonveg",
    "non-vegetarian": "nonveg",
    "jain": "jain",
    "egg": "egg",
    "eggetarian": "egg",
    "egg-etarian": "egg",
    "eggitarian": "egg",
    "ova": "egg",
    "ovovegetarian": "egg",
}

# Allergen aliases -> canonical dataset spelling (e.g., "peanuts" -> "peanut")
_ALLERGEN_ALIASES: Final[dict[str, str]] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "egg": "egg",
    "eggs": "egg",
    "gluten": "gluten",
    "wheat": "gluten",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "crustacean": "shellfish",
    "crustaceans": "shellfish",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
}

# Approximate city centroids derived from twiggy_genie_v1/restaurants.json.
# Used as default user coordinates when only a city name is supplied (e.g., /api/eval/token).
CITY_DEFAULT_COORDS: Final[dict[str, tuple[float, float]]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
}

# Map common city aliases to canonical dataset casing
_CITY_ALIASES: Final[dict[str, str]] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "chennai": "Chennai",
    "madras": "Chennai",
    "pune": "Pune",
}


def normalize_diet(value: str) -> str:
    """Normalize user-supplied diet strings to canonical DB enum values."""
    cleaned = " ".join(value.strip().lower().split())
    canonical = _DIET_ALIASES.get(cleaned)
    if canonical is None:
        raise ValueError(
            f"Unsupported diet '{value}'. Allowed values: veg, non-veg (nonveg), eggetarian (egg), jain."
        )
    return canonical


def normalize_allergens(values: list[str] | tuple[str, ...]) -> list[str]:
    """Normalize, deduplicate, and sort allergen names.

    Unknown allergen tokens are preserved (lowercased, underscore-separated)
    so safety checks fail closed rather than silently dropping restrictions.
    """
    normalized: set[str] = set()
    for raw in values:
        cleaned = " ".join(raw.strip().lower().split())
        if not cleaned:
            continue
        canonical = _ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_").replace("-", "_"))
        normalized.add(canonical)
    return sorted(normalized)


def normalize_city(value: str) -> str:
    """Normalize known Indian city names to dataset casing."""
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        raise ValueError("City must not be empty.")
    return _CITY_ALIASES.get(cleaned.lower(), cleaned)


def default_coords_for_city(city: str) -> tuple[float | None, float | None]:
    """Return default (lat, lng) for known cities, else (None, None)."""
    return CITY_DEFAULT_COORDS.get(city.strip().lower(), (None, None))
