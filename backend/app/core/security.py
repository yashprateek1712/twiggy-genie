"""Password hashing (bcrypt) and JWT token helpers (PyJWT).

Why bcrypt directly instead of passlib?
passlib is largely unmaintained and breaks with modern bcrypt (>=4.1) on
Python 3.13. Using bcrypt directly is minimal, explicit, and audited.

Why PyJWT instead of python-jose?
python-jose has had maintenance/security concerns; PyJWT is actively
maintained and lightweight for standard HS256 bearer tokens.
"""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core.config import get_settings


class TokenValidationError(Exception):
    """Raised when a bearer JWT cannot be verified."""


def hash_password(plain_password: str) -> str:
    """Hash a UTF-8 password with a per-user random bcrypt salt."""
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes for bcrypt.")
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password_bytes, salt).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash in constant time."""
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


def generate_unusable_password_hash() -> str:
    """Generate a random bcrypt hash for eval-only accounts that disallow password login."""
    return hash_password(secrets.token_urlsafe(32))


def create_access_token(
    user_id: str,
    *,
    is_eval_user: bool = False,
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 JWT bearer token.

    Returns (encoded_token, expires_in_seconds).
    """
    settings = get_settings()
    ttl_minutes = expires_minutes if expires_minutes is not None else settings.JWT_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=ttl_minutes)

    payload: dict[str, Any] = {
        "sub": user_id,
        "iss": settings.JWT_ISSUER,
        "iat": int(now.timestamp()),
        "nbf": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": str(uuid.uuid4()),
        "typ": "access",
        "eval": is_eval_user,
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, ttl_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    """Validate signature, issuer, expiry, and required claims of a bearer JWT."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            options={"require": ["sub", "exp", "iat", "iss", "jti", "typ"]},
        )
    except InvalidTokenError as exc:
        raise TokenValidationError(f"Invalid or expired token: {exc}") from exc

    if payload.get("typ") != "access":
        raise TokenValidationError("Invalid token type.")
    if not isinstance(payload.get("sub"), str) or not payload["sub"].strip():
        raise TokenValidationError("Token missing valid subject claim.")
    return payload
