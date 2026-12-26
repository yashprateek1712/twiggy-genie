"""Authentication and user provisioning service layer."""

from __future__ import annotations

import logging
import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.constants import default_coords_for_city
from app.core.security import (
    create_access_token,
    generate_unusable_password_hash,
    hash_password,
    verify_password,
)
from app.models.cart import Cart
from app.models.user import User
from app.schemas.auth import EvalTokenRequest, LoginRequest, ProfileUpdateRequest, RegisterRequest

logger = logging.getLogger(__name__)


class EmailAlreadyExistsError(Exception):
    """Raised when registering with an email that is already in use."""


class InvalidCredentialsError(Exception):
    """Raised when login email/password verification fails."""


def _resolve_coordinates(
    city: str, lat: float | None, lng: float | None
) -> tuple[float | None, float | None]:
    if lat is not None and lng is not None:
        return lat, lng
    return default_coords_for_city(city)


def register_user(db: Session, payload: RegisterRequest) -> tuple[User, str, int]:
    """Create a new user + empty cart and return (user, token, expires_in)."""
    email = payload.email.lower().strip()
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        raise EmailAlreadyExistsError("An account with this email already exists.")

    lat, lng = _resolve_coordinates(payload.city, payload.lat, payload.lng)
    address = payload.address.strip() or f"{payload.city} City Center"

    user = User(
        email=email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        address=address,
        lat=lat,
        lng=lng,
        default_budget=payload.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.flush()  # Populate user.id before creating the user's Cart

    # Provision the user's isolated cart eagerly so every account starts with one
    db.add(Cart(user_id=user.id))

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise EmailAlreadyExistsError("An account with this email already exists.") from exc

    db.refresh(user)
    token, expires_in = create_access_token(user.id, is_eval_user=False)
    logger.info("Registered user_id=%s city=%s diet=%s", user.id, user.city, user.diet)
    return user, token, expires_in


def authenticate_user(db: Session, payload: LoginRequest) -> tuple[User, str, int]:
    """Verify credentials and issue a signed bearer JWT."""
    email = payload.email.lower().strip()
    user = db.scalar(select(User).where(User.email == email))

    # Reject unknown, inactive, eval-only, or wrong-password logins with one generic error
    if (
        user is None
        or not user.is_active
        or user.is_eval_user
        or not verify_password(payload.password, user.password_hash)
    ):
        raise InvalidCredentialsError("Invalid email or password.")

    token, expires_in = create_access_token(user.id, is_eval_user=False)
    logger.info("Authenticated user_id=%s", user.id)
    return user, token, expires_in


def update_user_profile(db: Session, user: User, payload: ProfileUpdateRequest) -> User:
    """Apply partial profile updates to the authenticated user."""
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return user

    for field, value in updates.items():
        if field == "full_name" and value is not None:
            setattr(user, field, " ".join(value.strip().split()))
        elif field == "address" and value is not None:
            setattr(user, field, value.strip())
        else:
            setattr(user, field, value)

    # Recompute default city coords only when city changed without explicit lat/lng
    if "city" in updates and "lat" not in updates and "lng" not in updates:
        user.lat, user.lng = default_coords_for_city(user.city)

    db.commit()
    db.refresh(user)
    logger.info("Updated profile for user_id=%s fields=%s", user.id, sorted(updates.keys()))
    return user


def create_eval_user_and_token(db: Session, payload: EvalTokenRequest) -> tuple[User, str]:
    """Provision an isolated fresh user for evaluation and return (user, bearer_jwt)."""
    eval_uid = str(uuid.uuid4())
    email = f"eval-{eval_uid}@eval.example.com"
    lat, lng = _resolve_coordinates(payload.city, payload.lat, payload.lng)
    address = (payload.address or "").strip() or f"{payload.city} Eval Hub"

    user = User(
        id=eval_uid,
        email=email,
        full_name="Evaluation User",
        password_hash=generate_unusable_password_hash(),
        diet=payload.diet,
        allergens=payload.allergens,
        city=payload.city,
        address=address,
        lat=lat,
        lng=lng,
        default_budget=payload.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.flush()
    db.add(Cart(user_id=user.id))
    db.commit()
    db.refresh(user)

    token, _ = create_access_token(user.id, is_eval_user=True)
    logger.info(
        "Created eval user_id=%s city=%s diet=%s allergens=%s budget=%s",
        user.id,
        user.city,
        user.diet,
        user.allergens,
        user.default_budget,
    )
    return user, token
