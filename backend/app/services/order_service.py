"""Order preview, secure single-use confirmation, placement, tracking, cancellation, and simulation."""

from __future__ import annotations

import hashlib
import json
import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Final

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.db.base import utcnow
from app.models.cart import Cart
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.order import Order, OrderItem
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.cart_service import get_or_create_cart, serialize_cart
from app.services.eta import calculate_delivery_fee, calculate_eta_minutes
from app.services.exceptions import (
    CartChangedError,
    ConfirmationAlreadyUsedError,
    ConfirmationExpiredError,
    ConfirmationInvalidError,
    EmptyCartError,
    HighValueConfirmationRequiredError,
    InvalidOrderTransitionError,
    NotFoundError,
    OrderNotCancellableError,
)
from app.services.guardrails import (
    HIGH_VALUE_THRESHOLD_INR,
    enforce_dish_allowed_for_user,
    enforce_restaurant_open,
    requires_high_value_confirmation,
)

logger = logging.getLogger(__name__)

# Strict forward-only lifecycle transitions (M2)
NEXT_ORDER_STATUS: Final[dict[str, str]] = {
    "PLACED": "ACCEPTED",
    "ACCEPTED": "PREPARING",
    "PREPARING": "OUT_FOR_DELIVERY",
    "OUT_FOR_DELIVERY": "DELIVERED",
}

CANCELLABLE_STATUSES: Final[frozenset[str]] = frozenset({"PLACED", "ACCEPTED"})

_STATUS_TIMESTAMP_FIELD: Final[dict[str, str]] = {
    "ACCEPTED": "accepted_at",
    "PREPARING": "preparing_at",
    "OUT_FOR_DELIVERY": "out_for_delivery_at",
    "DELIVERED": "delivered_at",
}


def _as_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes back to timezone-aware UTC for safe comparisons."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _resolve_delivery_address(user: User, delivery_address: str | None) -> str:
    if delivery_address and delivery_address.strip():
        return delivery_address.strip()
    if user.address and user.address.strip():
        return user.address.strip()
    return f"{user.city} City Center"


def compute_cart_hash(
    *,
    user_id: str,
    restaurant_id: str,
    delivery_address: str,
    total_amount: int,
    items: list[tuple[str, int, int]],
) -> str:
    """Compute a deterministic SHA-256 fingerprint of the orderable cart snapshot."""
    canonical = {
        "user_id": user_id,
        "restaurant_id": restaurant_id,
        "delivery_address": delivery_address.strip(),
        "total_amount": total_amount,
        "items": sorted([dish_id, qty, unit_price] for dish_id, qty, unit_price in items),
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _validate_cart_for_checkout(
    db: Session,
    user: User,
    cart: Cart,
) -> tuple[Restaurant, list[tuple[Dish, int, int]], int, int, int, int]:
    """Re-check open status, diet, allergens, and live catalog prices for every cart item.

    Returns (restaurant, [(dish, qty, unit_price)], subtotal, delivery_fee, total_amount, eta_minutes).
    """
    if not cart.items or cart.restaurant_id is None:
        raise EmptyCartError("Your cart is empty. Add at least one dish before previewing or placing an order.")

    restaurant = db.get(Restaurant, cart.restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{cart.restaurant_id}' no longer exists.")

    enforce_restaurant_open(restaurant)

    validated_items: list[tuple[Dish, int, int]] = []
    subtotal = 0
    max_prep = 0
    for item in cart.items:
        dish = db.get(Dish, item.dish_id)
        if dish is None:
            raise NotFoundError(f"Dish '{item.dish_id}' no longer exists.")
        enforce_dish_allowed_for_user(user, dish, restaurant)
        unit_price = dish.price
        subtotal += unit_price * item.quantity
        max_prep = max(max_prep, dish.prep_minutes)
        validated_items.append((dish, item.quantity, unit_price))

    delivery_fee = calculate_delivery_fee(subtotal)
    total_amount = subtotal + delivery_fee
    _, _, eta_minutes = calculate_eta_minutes(
        max_prep, restaurant.lat, restaurant.lng, user.lat, user.lng
    )
    return restaurant, validated_items, subtotal, delivery_fee, total_amount, eta_minutes


def preview_order(
    db: Session,
    user: User,
    *,
    delivery_address: str | None = None,
) -> dict[str, Any]:
    """Validate the cart and issue a user-bound, expiring, single-use confirmation ID."""
    cart = get_or_create_cart(db, user)
    restaurant, validated_items, subtotal, delivery_fee, total_amount, eta_minutes = (
        _validate_cart_for_checkout(db, user, cart)
    )

    address = _resolve_delivery_address(user, delivery_address)
    cart_hash = compute_cart_hash(
        user_id=user.id,
        restaurant_id=restaurant.id,
        delivery_address=address,
        total_amount=total_amount,
        items=[(d.id, qty, unit_price) for d, qty, unit_price in validated_items],
    )

    settings = get_settings()
    now = utcnow()
    expires_at = now + timedelta(minutes=settings.CONFIRMATION_TTL_MINUTES)
    high_value = requires_high_value_confirmation(total_amount)

    confirmation = OrderConfirmation(
        id=str(uuid.uuid4()),
        user_id=user.id,
        cart_id=cart.id,
        cart_hash=cart_hash,
        cart_version=cart.version,
        total_amount=total_amount,
        requires_high_value_confirm=high_value,
        high_value_confirmed=False,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    cart_view = serialize_cart(cart, user)
    warnings: list[str] = []
    if high_value:
        warnings.append(
            f"High-value order: total Rs. {total_amount} exceeds Rs. {HIGH_VALUE_THRESHOLD_INR}. "
            "Explicit secondary confirmation (high_value_confirmed=true) is required to place this order."
        )

    logger.info(
        "Issued preview confirmation_id=%s user_id=%s total=%d high_value=%s expires_at=%s",
        confirmation.id,
        user.id,
        total_amount,
        high_value,
        expires_at.isoformat(),
    )

    return {
        "confirmation_id": confirmation.id,
        "expires_at": _as_utc(confirmation.expires_at).isoformat(),
        "cart_version": cart.version,
        "restaurant": cart_view["restaurant"],
        "items": cart_view["items"],
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "total_amount": total_amount,
        "delivery_address": address,
        "estimated_eta_minutes": eta_minutes,
        "high_value_threshold": HIGH_VALUE_THRESHOLD_INR,
        "requires_high_value_confirm": high_value,
        "warnings": warnings,
        "next_step": (
            "Ask the user to confirm this order preview (and explicitly confirm the high-value total "
            "above Rs. 2,000) before calling place_order."
            if high_value
            else "Ask the user for explicit confirmation before calling place_order with this confirmation_id."
        ),
    }


def serialize_order(order: Order) -> dict[str, Any]:
    """Serialize an Order with its immutable items and full lifecycle timestamps."""
    return {
        "order_id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant.name if order.restaurant else order.restaurant_id,
        "confirmation_id": order.confirmation_id,
        "status": order.status,
        "subtotal": order.subtotal,
        "delivery_fee": order.delivery_fee,
        "total_amount": order.total_amount,
        "delivery_address": order.delivery_address,
        "estimated_eta_minutes": order.estimated_eta_minutes,
        "cancellation_reason": order.cancellation_reason,
        "can_cancel": order.status in CANCELLABLE_STATUSES,
        "next_status": NEXT_ORDER_STATUS.get(order.status),
        "items": [
            {
                "dish_id": item.dish_id,
                "dish_name": item.dish_name,
                "unit_price": item.unit_price,
                "quantity": item.quantity,
                "line_total": item.line_total,
            }
            for item in sorted(order.items, key=lambda oi: oi.dish_id)
        ],
        "timestamps": {
            "placed_at": _as_utc(order.placed_at).isoformat(),
            "accepted_at": _as_utc(order.accepted_at).isoformat() if order.accepted_at else None,
            "preparing_at": _as_utc(order.preparing_at).isoformat() if order.preparing_at else None,
            "out_for_delivery_at": (
                _as_utc(order.out_for_delivery_at).isoformat() if order.out_for_delivery_at else None
            ),
            "delivered_at": _as_utc(order.delivered_at).isoformat() if order.delivered_at else None,
            "cancelled_at": _as_utc(order.cancelled_at).isoformat() if order.cancelled_at else None,
        },
    }


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str | None,
    high_value_confirmed: bool = False,
    delivery_address: str | None = None,
) -> dict[str, Any]:
    """Place an order ONLY after validating every confirmation and safety invariant."""
    if not confirmation_id or not confirmation_id.strip():
        raise ConfirmationInvalidError(
            "A valid confirmation_id from preview_order is required before placing an order."
        )
    cid = confirmation_id.strip()

    confirmation = db.get(OrderConfirmation, cid)
    # Return the same generic error for missing or cross-user IDs to avoid leaking existence
    if confirmation is None or confirmation.user_id != user.id:
        raise ConfirmationInvalidError("Invalid confirmation_id. Call preview_order to obtain a new one.")

    if confirmation.used_at is not None:
        raise ConfirmationAlreadyUsedError(
            "This confirmation_id has already been used. Call preview_order before placing another order."
        )

    now = utcnow()
    if _as_utc(confirmation.expires_at) <= now:
        raise ConfirmationExpiredError(
            "This confirmation_id has expired. Call preview_order again to refresh your order preview."
        )

    cart = get_or_create_cart(db, user)
    restaurant, validated_items, subtotal, delivery_fee, total_amount, eta_minutes = (
        _validate_cart_for_checkout(db, user, cart)
    )

    address = _resolve_delivery_address(user, delivery_address)
    current_hash = compute_cart_hash(
        user_id=user.id,
        restaurant_id=restaurant.id,
        delivery_address=address,
        total_amount=total_amount,
        items=[(d.id, qty, unit_price) for d, qty, unit_price in validated_items],
    )

    if confirmation.cart_version != cart.version or confirmation.cart_hash != current_hash:
        raise CartChangedError(
            "Your cart or delivery address changed after preview_order. "
            "Call preview_order again and confirm the updated summary."
        )

    if (confirmation.requires_high_value_confirm or requires_high_value_confirmation(total_amount)) and not high_value_confirmed:
        raise HighValueConfirmationRequiredError(
            f"Order total Rs. {total_amount} exceeds Rs. {HIGH_VALUE_THRESHOLD_INR}. "
            "Please ask the user for explicit extra confirmation and retry with high_value_confirmed=true.",
            details={
                "total_amount": total_amount,
                "high_value_threshold": HIGH_VALUE_THRESHOLD_INR,
            },
        )

    # Atomic conditional update prevents concurrent double-spend/replay races
    claim_result = db.execute(
        update(OrderConfirmation)
        .where(
            OrderConfirmation.id == confirmation.id,
            OrderConfirmation.user_id == user.id,
            OrderConfirmation.used_at.is_(None),
        )
        .values(used_at=now, high_value_confirmed=bool(high_value_confirmed))
    )
    if claim_result.rowcount != 1:
        db.rollback()
        raise ConfirmationAlreadyUsedError(
            "This confirmation_id has already been consumed by another request."
        )

    order = Order(
        id=str(uuid.uuid4()),
        user_id=user.id,
        restaurant_id=restaurant.id,
        confirmation_id=confirmation.id,
        status="PLACED",
        subtotal=subtotal,
        delivery_fee=delivery_fee,
        total_amount=total_amount,
        delivery_address=address,
        delivery_lat=user.lat,
        delivery_lng=user.lng,
        estimated_eta_minutes=eta_minutes,
        placed_at=now,
    )
    db.add(order)
    db.flush()

    for dish, qty, unit_price in validated_items:
        db.add(
            OrderItem(
                order_id=order.id,
                dish_id=dish.id,
                dish_name=dish.name,
                unit_price=unit_price,
                quantity=qty,
                line_total=unit_price * qty,
            )
        )

    # Empty the user's cart atomically inside the same transaction
    for item in list(cart.items):
        db.delete(item)
    cart.items.clear()
    cart.restaurant_id = None
    cart.restaurant = None
    cart.version += 1

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise ConfirmationAlreadyUsedError(
            "Duplicate order prevented: confirmation_id was already used."
        ) from exc

    logger.info(
        "Placed order_id=%s user_id=%s restaurant_id=%s total=%d confirmation_id=%s",
        order.id,
        user.id,
        restaurant.id,
        total_amount,
        confirmation.id,
    )
    return track_order(db, user, order.id)


def _get_user_order(db: Session, user: User, order_id: str) -> Order:
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.id == order_id.strip(), Order.user_id == user.id)
    )
    order = db.scalar(stmt)
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found.")
    return order


def track_order(db: Session, user: User, order_id: str) -> dict[str, Any]:
    """Return full status and timeline for an order owned by the authenticated user."""
    order = _get_user_order(db, user, order_id)
    return serialize_order(order)


def list_orders(db: Session, user: User, *, limit: int = 20) -> list[dict[str, Any]]:
    """List the authenticated user's orders newest-first."""
    stmt = (
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.user_id == user.id)
        .order_by(Order.placed_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return [serialize_order(order) for order in db.scalars(stmt).all()]


def cancel_order(
    db: Session,
    user: User,
    order_id: str,
    *,
    reason: str | None = None,
) -> dict[str, Any]:
    """Cancel an owned order if it has not yet entered PREPARING or a later stage."""
    order = _get_user_order(db, user, order_id)
    if order.status not in CANCELLABLE_STATUSES:
        raise OrderNotCancellableError(
            f"Order '{order.id}' cannot be cancelled in status '{order.status}'. "
            "Cancellation is allowed only in PLACED or ACCEPTED states.",
            details={"order_id": order.id, "status": order.status},
        )

    now = utcnow()
    order.status = "CANCELLED"
    order.cancelled_at = now
    order.cancellation_reason = (reason or "Cancelled by user").strip()[:500]
    db.commit()
    logger.info("Cancelled order_id=%s user_id=%s", order.id, user.id)
    return track_order(db, user, order.id)


def advance_order_status(db: Session, user: User, order_id: str) -> dict[str, Any]:
    """Advance an owned order one step through the lifecycle simulator."""
    order = _get_user_order(db, user, order_id)
    _advance_order_in_place(order, utcnow())
    db.commit()
    logger.info("Advanced order_id=%s to status=%s", order.id, order.status)
    return track_order(db, user, order.id)


def _advance_order_in_place(order: Order, now: datetime) -> str:
    next_status = NEXT_ORDER_STATUS.get(order.status)
    if next_status is None:
        raise InvalidOrderTransitionError(
            f"Order '{order.id}' is in terminal status '{order.status}' and cannot advance further.",
            details={"order_id": order.id, "status": order.status},
        )
    order.status = next_status
    ts_field = _STATUS_TIMESTAMP_FIELD[next_status]
    setattr(order, ts_field, now)
    return next_status


def advance_all_active_orders(db: Session, *, min_step_age_seconds: int = 0) -> list[dict[str, str]]:
    """Advance all non-terminal orders whose last transition is older than min_step_age_seconds."""
    now = utcnow()
    stmt = select(Order).where(Order.status.in_(tuple(NEXT_ORDER_STATUS.keys())))
    orders = db.scalars(stmt).all()
    transitions: list[dict[str, str]] = []

    for order in orders:
        if min_step_age_seconds > 0:
            last_change = _as_utc(order.updated_at or order.placed_at)
            if (now - last_change).total_seconds() < min_step_age_seconds:
                continue
        old_status = order.status
        new_status = _advance_order_in_place(order, now)
        transitions.append({"order_id": order.id, "from": old_status, "to": new_status})

    if transitions:
        db.commit()
        logger.info("Simulator advanced %d orders: %s", len(transitions), transitions)
    return transitions
