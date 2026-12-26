"""FastAPI dependencies shared across authenticated endpoints."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import TokenValidationError, decode_access_token
from app.db.session import get_db
from app.models.user import User

# auto_error=False lets us return consistent 401 WWW-Authenticate headers
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Resolve and validate the authenticated user from the Bearer JWT.

    Always fetches the User row from the database so profile changes
    (diet, allergens, city) take effect immediately and inactive users
    cannot keep using old tokens.
    """
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Missing, invalid, or expired authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        payload = decode_access_token(credentials.credentials)
    except TokenValidationError:
        raise unauthorized

    user_id = payload["sub"]
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise unauthorized

    return user
