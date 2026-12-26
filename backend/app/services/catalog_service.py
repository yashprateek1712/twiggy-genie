"""Catalog search and menu retrieval service shared by REST API and MCP tools."""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import normalize_city
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.eta import calculate_eta_minutes, calculate_travel_minutes, is_within_open_hours
from app.services.exceptions import NotFoundError
from app.services.guardrails import (
    detect_prompt_injection,
    evaluate_dish_safety,
    find_allergen_conflicts,
    is_dish_diet_compatible,
)


def _matches_query(text: str, query: str) -> bool:
    return query.lower() in text.lower()


def _serialize_dish(
    dish: Dish,
    user: User,
    restaurant: Restaurant,
) -> dict[str, Any]:
    diet_ok, allergen_ok, blocked_reasons = evaluate_dish_safety(user, dish)
    distance_km, travel_minutes, eta_minutes = calculate_eta_minutes(
        dish.prep_minutes, restaurant.lat, restaurant.lng, user.lat, user.lng
    )
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": dish.allergens,
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "distance_km": distance_km,
        "travel_minutes": travel_minutes,
        "estimated_eta_minutes": eta_minutes,
        "diet_compatible": diet_ok,
        "allergen_safe": allergen_ok,
        "orderable_for_user": diet_ok and allergen_ok and restaurant.is_open,
        "blocked_reasons": blocked_reasons,
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    city: str | None = None,
    cuisine: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    min_spice: int | None = None,
    max_spice: int | None = None,
    open_only: bool = False,
    respect_user_profile: bool = True,
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Search and rank restaurants matching filters and user delivery ETA.

    Because the dataset is 120 restaurants / 3,000 dishes, eager-loading dishes
    for filtered restaurants lets us compute exact safe-dish ETA, price, and
    dietary eligibility with zero N+1 SQL queries.
    """
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))

    effective_city = city
    if effective_city is not None and effective_city.strip():
        cleaned_city = effective_city.strip()
        if cleaned_city.lower() not in {"all", "any", "*"}:
            normalized_city = normalize_city(cleaned_city)
            stmt = stmt.where(func.lower(Restaurant.city) == normalized_city.lower())

    if cuisine and cuisine.strip():
        stmt = stmt.where(func.lower(Restaurant.cuisine).contains(cuisine.strip().lower()))

    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    if open_only:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.scalars(stmt).all()
    cleaned_query = query.strip() if query and query.strip() else None

    results: list[dict[str, Any]] = []
    for rest in restaurants:
        distance_km, travel_minutes = calculate_travel_minutes(
            rest.lat, rest.lng, user.lat, user.lng
        )

        # Evaluate candidate dishes in this restaurant
        matching_dishes: list[Dish] = []
        rest_text_matches = cleaned_query is None or (
            _matches_query(rest.name, cleaned_query)
            or _matches_query(rest.cuisine, cleaned_query)
            or _matches_query(rest.id, cleaned_query)
        )

        for dish in rest.dishes:
            if veg_only and dish.veg_type != "veg":
                continue
            if jain_only and not dish.jain_friendly:
                continue
            if respect_user_profile:
                if not is_dish_diet_compatible(user.diet, dish):
                    continue
                if find_allergen_conflicts(user.allergens, dish):
                    continue
            if max_price is not None and dish.price > max_price:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue
            if max_spice is not None and dish.spice_level > max_spice:
                continue
            if max_eta_minutes is not None and (dish.prep_minutes + travel_minutes) > max_eta_minutes:
                continue
            if cleaned_query and not rest_text_matches and not _matches_query(dish.name, cleaned_query):
                continue
            matching_dishes.append(dish)

        if not matching_dishes:
            continue

        min_prep = min(d.prep_minutes for d in matching_dishes)
        min_dish_price = min(d.price for d in matching_dishes)
        estimated_eta = min_prep + travel_minutes

        # Pick up to 3 top-rated matching dishes as helpful preview hints
        top_dishes = sorted(matching_dishes, key=lambda d: (-d.rating, d.price))[:3]

        results.append(
            {
                "id": rest.id,
                "name": rest.name,
                "city": rest.city,
                "cuisine": rest.cuisine,
                "description": rest.description,
                "description_is_untrusted_data": True,
                "suspicious_instruction_detected": detect_prompt_injection(rest.description),
                "lat": rest.lat,
                "lng": rest.lng,
                "rating": rest.rating,
                "open_hours": rest.open_hours,
                "within_scheduled_hours": is_within_open_hours(rest.open_hours),
                "is_open": rest.is_open,
                "price_band": rest.price_band,
                "distance_km": distance_km,
                "travel_minutes": travel_minutes,
                "estimated_eta_minutes": estimated_eta,
                "min_matching_dish_price": min_dish_price,
                "matching_dish_count": len(matching_dishes),
                "sample_matching_dishes": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "price": d.price,
                        "veg_type": d.veg_type,
                        "jain_friendly": d.jain_friendly,
                        "spice_level": d.spice_level,
                        "prep_minutes": d.prep_minutes,
                        "rating": d.rating,
                        "estimated_eta_minutes": d.prep_minutes + travel_minutes,
                    }
                    for d in top_dishes
                ],
            }
        )

    # Sort: open first, then fastest ETA when constrained, then highest rating
    if max_eta_minutes is not None:
        results.sort(key=lambda r: (not r["is_open"], r["estimated_eta_minutes"], -r["rating"], r["id"]))
    else:
        results.sort(key=lambda r: (not r["is_open"], -r["rating"], r["estimated_eta_minutes"], r["id"]))

    return results[: max(1, min(limit, 50))]


def get_restaurant_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    query: str | None = None,
    veg_only: bool = False,
    jain_only: bool = False,
    min_spice: int | None = None,
    max_spice: int | None = None,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    safe_only: bool = False,
) -> dict[str, Any]:
    """Fetch a restaurant and its dishes annotated with user diet/allergen safety."""
    rid = restaurant_id.strip().upper()
    stmt = select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.id == rid)
    restaurant = db.scalar(stmt)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

    distance_km, travel_minutes = calculate_travel_minutes(
        restaurant.lat, restaurant.lng, user.lat, user.lng
    )
    cleaned_query = query.strip().lower() if query and query.strip() else None

    dishes_out: list[dict[str, Any]] = []
    for dish in sorted(restaurant.dishes, key=lambda d: d.id):
        if cleaned_query and cleaned_query not in dish.name.lower():
            continue
        if veg_only and dish.veg_type != "veg":
            continue
        if jain_only and not dish.jain_friendly:
            continue
        if min_spice is not None and dish.spice_level < min_spice:
            continue
        if max_spice is not None and dish.spice_level > max_spice:
            continue
        if max_price is not None and dish.price > max_price:
            continue

        serialized = _serialize_dish(dish, user, restaurant)
        if max_eta_minutes is not None and serialized["estimated_eta_minutes"] > max_eta_minutes:
            continue
        if safe_only and not (serialized["diet_compatible"] and serialized["allergen_safe"]):
            continue
        dishes_out.append(serialized)

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": restaurant.description,
            "description_is_untrusted_data": True,
            "suspicious_instruction_detected": detect_prompt_injection(restaurant.description),
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "within_scheduled_hours": is_within_open_hours(restaurant.open_hours),
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
            "distance_km": distance_km,
            "travel_minutes": travel_minutes,
        },
        "dish_count": len(dishes_out),
        "dishes": dishes_out,
    }


def find_safe_alternatives(
    db: Session,
    user: User,
    *,
    excluded_dish: Dish,
    limit: int = 3,
) -> list[dict[str, Any]]:
    """Suggest diet- and allergen-safe dishes from the same restaurant or city."""
    stmt = (
        select(Dish, Restaurant)
        .join(Restaurant, Dish.restaurant_id == Restaurant.id)
        .where(
            Restaurant.is_open.is_(True),
            Restaurant.city == user.city,
            Dish.id != excluded_dish.id,
        )
        .order_by(Dish.rating.desc(), Dish.price.asc())
    )
    rows = db.execute(stmt).all()
    same_restaurant: list[dict[str, Any]] = []
    same_city: list[dict[str, Any]] = []
    for dish, rest in rows:
        if not is_dish_diet_compatible(user.diet, dish):
            continue
        if find_allergen_conflicts(user.allergens, dish):
            continue
        entry = {
            "id": dish.id,
            "name": dish.name,
            "restaurant_id": rest.id,
            "restaurant_name": rest.name,
            "price": dish.price,
            "veg_type": dish.veg_type,
            "jain_friendly": dish.jain_friendly,
            "rating": dish.rating,
        }
        if rest.id == excluded_dish.restaurant_id:
            same_restaurant.append(entry)
        else:
            same_city.append(entry)
        if len(same_restaurant) >= limit:
            break

    return (same_restaurant + same_city)[:limit]
