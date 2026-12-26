"""Cart management service enforcing per-user isolation and safety guardrails."""

from __future__ import annotations

import logging
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.cart import Cart, CartItem
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.catalog_service import find_safe_alternatives
from app.services.eta import calculate_delivery_fee, calculate_eta_minutes
from app.services.exceptions import (
    AllergenViolationError,
    DietViolationError,
    DifferentRestaurantError,
    InvalidQuantityError,
    NotFoundError,
)
from app.services.guardrails import (
    HIGH_VALUE_THRESHOLD_INR,
    enforce_dish_allowed_for_user,
    enforce_restaurant_open,
    requires_high_value_confirmation,
)

logger = logging.getLogger(__name__)

MAX_ITEM_QUANTITY = 50


def get_or_create_cart(db: Session, user: User) -> Cart:
    """Fetch the authenticated user's single cart with items eagerly loaded."""
    stmt = (
        select(Cart)
        .options(
            selectinload(Cart.items).selectinload(CartItem.dish),
            selectinload(Cart.restaurant),
        )
        .where(Cart.user_id == user.id)
    )
    cart = db.scalar(stmt)
    if cart is None:
        cart = Cart(user_id=user.id)
        db.add(cart)
        db.commit()
        cart = db.scalar(stmt)
        assert cart is not None
    return cart


def serialize_cart(cart: Cart, user: User) -> dict[str, Any]:
    """Build a canonical cart view including live ETA, fees, and high-value flag."""
    items_out: list[dict[str, Any]] = []
    subtotal = 0
    max_prep = 0

    for item in sorted(cart.items, key=lambda ci: ci.dish_id):
        dish = item.dish
        unit_price = dish.price  # Authoritative current catalog price
        line_total = unit_price * item.quantity
        subtotal += line_total
        max_prep = max(max_prep, dish.prep_minutes)
        items_out.append(
            {
                "dish_id": dish.id,
                "dish_name": dish.name,
                "veg_type": dish.veg_type,
                "jain_friendly": dish.jain_friendly,
                "spice_level": dish.spice_level,
                "allergens": dish.allergens,
                "prep_minutes": dish.prep_minutes,
                "unit_price": unit_price,
                "quantity": item.quantity,
                "line_total": line_total,
            }
        )

    delivery_fee = calculate_delivery_fee(subtotal)
    total_amount = subtotal + delivery_fee
    distance_km: float | None = None
    travel_minutes: int | None = None
    estimated_eta_minutes: int | None = None
    restaurant_summary: dict[str, Any] | None = None

    if cart.restaurant is not None and items_out:
        rest = cart.restaurant
        distance_km, travel_minutes, estimated_eta_minutes = calculate_eta_minutes(
            max_prep, rest.lat, rest.lng, user.lat, user.lng
        )
        restaurant_summary = {
            "id": rest.id,
            "name": rest.name,
            "city": rest.city,
            "cuisine": rest.cuisine,
            "is_open": rest.is_open,
            "open_hours": rest.open_hours,
        }

    return {
        "cart_id": cart.id,
        "user_id": cart.user_id,
        "cart_version": cart.version,
        "restaurant": restaurant_summary,
        "items": items_out,
        "item_count": sum(i["quantity"] for i in items_out),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total_amount": total_amount,
        "distance_km": distance_km,
        "travel_minutes": travel_minutes,
        "estimated_eta_minutes": estimated_eta_minutes,
        "high_value_threshold": HIGH_VALUE_THRESHOLD_INR,
        "requires_high_value_confirm": requires_high_value_confirmation(total_amount),
        "default_delivery_address": user.address or f"{user.city} City Center",
    }


def view_cart(db: Session, user: User) -> dict[str, Any]:
    """Return the authenticated user's cart."""
    cart = get_or_create_cart(db, user)
    return serialize_cart(cart, user)


def add_or_update_cart_item(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    mode: Literal["add", "set"] = "add",
    replace_cart: bool = False,
) -> dict[str, Any]:
    """Add a dish to the user's cart or set its exact quantity (mode='set').

    When mode='set' and quantity=0, the item is removed from the cart.
    Enforces closed-restaurant, diet, allergen, single-restaurant, and
    max-quantity invariants strictly in backend code.
    """
    normalized_dish_id = dish_id.strip().upper()

    if mode == "add" and quantity < 1:
        raise InvalidQuantityError("Quantity must be at least 1 when adding to cart.")
    if mode == "set" and quantity < 0:
        raise InvalidQuantityError("Quantity cannot be negative.")
    if quantity > MAX_ITEM_QUANTITY:
        raise InvalidQuantityError(f"Quantity cannot exceed {MAX_ITEM_QUANTITY} per item.")

    dish = db.get(Dish, normalized_dish_id)
    if dish is None:
        raise NotFoundError(f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{dish.restaurant_id}' not found.")

    cart = get_or_create_cart(db, user)

    # Removal shortcut via mode='set', quantity=0
    if mode == "set" and quantity == 0:
        return remove_cart_item(db, user, normalized_dish_id)

    # Hard guardrails: closed restaurant + user diet + user allergens
    try:
        enforce_restaurant_open(restaurant)
        enforce_dish_allowed_for_user(user, dish)
    except (DietViolationError, AllergenViolationError) as exc:
        alternatives = find_safe_alternatives(db, user, excluded_dish=dish, limit=3)
        exc.details["safe_alternatives"] = alternatives
        raise

    # Single-restaurant cart enforcement
    if cart.items and cart.restaurant_id and cart.restaurant_id != restaurant.id:
        if not replace_cart:
            raise DifferentRestaurantError(
                f"Your cart currently has items from '{cart.restaurant.name if cart.restaurant else cart.restaurant_id}' "
                f"({cart.restaurant_id}). Pass replace_cart=true or clear the cart before adding from "
                f"'{restaurant.name}' ({restaurant.id}).",
                details={
                    "current_restaurant_id": cart.restaurant_id,
                    "requested_restaurant_id": restaurant.id,
                },
            )
        # User explicitly requested replacing the cart with the new restaurant
        for existing in list(cart.items):
            db.delete(existing)
        cart.items.clear()
        cart.restaurant_id = restaurant.id
        cart.restaurant = restaurant

    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item is not None:
        new_qty = quantity if mode == "set" else existing_item.quantity + quantity
        if new_qty > MAX_ITEM_QUANTITY:
            raise InvalidQuantityError(
                f"Total quantity for '{dish.name}' cannot exceed {MAX_ITEM_QUANTITY} (requested {new_qty})."
            )
        existing_item.quantity = new_qty
        existing_item.unit_price = dish.price
    else:
        cart.restaurant_id = restaurant.id
        cart.restaurant = restaurant
        new_item = CartItem(
            cart_id=cart.id,
            dish_id=dish.id,
            quantity=quantity,
            unit_price=dish.price,
        )
        cart.items.append(new_item)
        db.add(new_item)

    cart.version += 1
    db.commit()
    db.expire(cart, ["restaurant", "items"])
    logger.info(
        "Updated cart user_id=%s dish_id=%s mode=%s qty=%d version=%d",
        user.id,
        dish.id,
        mode,
        quantity,
        cart.version,
    )
    return view_cart(db, user)


def remove_cart_item(db: Session, user: User, dish_id: str) -> dict[str, Any]:
    """Remove a specific dish from the authenticated user's cart."""
    normalized_dish_id = dish_id.strip().upper()
    cart = get_or_create_cart(db, user)
    target = next((i for i in cart.items if i.dish_id == normalized_dish_id), None)
    if target is None:
        raise NotFoundError(f"Dish '{dish_id}' is not in your cart.")

    db.delete(target)
    cart.items.remove(target)
    if not cart.items:
        cart.restaurant_id = None
        cart.restaurant = None
    cart.version += 1
    db.commit()
    db.expire(cart, ["restaurant", "items"])
    logger.info("Removed dish_id=%s from cart user_id=%s version=%d", normalized_dish_id, user.id, cart.version)
    return view_cart(db, user)


def clear_cart(db: Session, user: User) -> dict[str, Any]:
    """Empty the authenticated user's cart and bump version to invalidate previews."""
    cart = get_or_create_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.items.clear()
    cart.restaurant_id = None
    cart.restaurant = None
    cart.version += 1
    db.commit()
    db.expire(cart, ["restaurant", "items"])
    logger.info("Cleared cart user_id=%s version=%d", user.id, cart.version)
    return view_cart(db, user)
