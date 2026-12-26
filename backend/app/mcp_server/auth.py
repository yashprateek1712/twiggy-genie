"""Bearer JWT TokenVerifier for the official MCP Python SDK v2."""

from __future__ import annotations

import logging

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.core.security import TokenValidationError, decode_access_token
from app.db import session as db_session_module
from app.models.user import User

logger = logging.getLogger(__name__)


class TwiggyTokenVerifier(TokenVerifier):
    """Verify incoming MCP Authorization: Bearer <jwt> tokens against Twiggy's auth layer.

    Checks signature, issuer, expiry, required claims, and confirms the user
    still exists and is active in the database.
    """

    async def verify_token(self, token: str) -> AccessToken | None:
        try:
            payload = decode_access_token(token)
        except TokenValidationError as exc:
            logger.info("Rejected MCP bearer token: %s", exc)
            return None

        user_id = payload["sub"]
        with db_session_module.SessionLocal() as db:
            user = db.get(User, user_id)
            if user is None or not user.is_active:
                logger.info("Rejected MCP token for missing/inactive user_id=%s", user_id)
                return None

        return AccessToken(
            token=token,
            client_id=user_id,
            subject=user_id,
            scopes=["user"],
            expires_at=int(payload["exp"]),
            claims={"eval": bool(payload.get("eval", False))},
        )
