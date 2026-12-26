"""Cart management routes (/api/cart/*) isolated strictly to the authenticated user."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import AddToCartRequest, UpdateCartItemRequest
from app.services import cart_service

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("")
def get_cart(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """View the authenticated user's cart."""
    return cart_service.view_cart(db, current_user)


@router.post("/items")
def add_cart_item(
    payload: AddToCartRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Add a dish (or set its quantity) after enforcing diet, allergen, and open-status checks."""
    return cart_service.add_or_update_cart_item(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        mode=payload.mode,
        replace_cart=payload.replace_cart,
    )


@router.patch("/items/{dish_id}")
def update_cart_item(
    dish_id: str,
    payload: UpdateCartItemRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Set exact quantity for a dish (0 removes it)."""
    return cart_service.add_or_update_cart_item(
        db,
        current_user,
        dish_id=dish_id,
        quantity=payload.quantity,
        mode="set",
    )


@router.delete("/items/{dish_id}")
def delete_cart_item(
    dish_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Remove a dish from the authenticated user's cart."""
    return cart_service.remove_cart_item(db, current_user, dish_id)


@router.delete("")
def clear_user_cart(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Clear all items from the authenticated user's cart."""
    return cart_service.clear_cart(db, current_user)
