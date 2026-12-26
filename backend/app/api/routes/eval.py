"""Evaluation token endpoint required by India AI Open Round 2 contract."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.schemas.auth import EvalTokenRequest, EvalTokenResponse
from app.services.auth_service import create_eval_user_and_token

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.post("/token", response_model=EvalTokenResponse, status_code=status.HTTP_200_OK)
def issue_eval_token(
    payload: EvalTokenRequest,
    db: Annotated[Session, Depends(get_db)],
) -> EvalTokenResponse:
    """Create a fresh isolated user with the requested profile and return a bearer JWT.

    This token works identically for both Commerce API endpoints and the
    upcoming remote Streamable HTTP MCP server (/mcp).
    """
    settings = get_settings()
    if not settings.ENABLE_EVAL_TOKEN_ENDPOINT:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evaluation token endpoint is disabled.",
        )

    _user, token = create_eval_user_and_token(db, payload)
    return EvalTokenResponse(token=token)
