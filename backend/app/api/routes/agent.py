"""Genie AI agent chat (SSE streaming + sync) and conversation history routes (/api/agent/*)."""

from __future__ import annotations

import json
from typing import Annotated, Any, AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agent.orchestrator import (
    delete_conversation,
    get_conversation_detail,
    list_conversations,
    run_genie_turn,
)
from app.api.deps import bearer_scheme, get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/api/agent", tags=["agent"])


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=64)


def _format_sse(event_name: str, data: dict[str, Any]) -> str:
    return f"event: {event_name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/status")
def agent_status() -> dict[str, Any]:
    """Report active LLM configuration without ever exposing API keys."""
    settings = get_settings()
    return {
        "provider": settings.resolved_llm_provider,
        "model": settings.resolved_llm_model,
        "base_url": settings.resolved_llm_base_url,
        "api_key_configured": bool(settings.resolved_llm_api_key),
        "mcp_server_url": settings.resolved_mcp_server_url,
    }


@router.post("/chat")
async def chat_stream(
    payload: AgentChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    """Stream Genie AI responses, visible tool-call traces, and live cart updates via SSE."""
    settings = get_settings()
    if not settings.resolved_llm_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"LLM API key not configured for provider '{settings.resolved_llm_provider}'. "
                "Set GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY, or LLM_API_KEY in .env."
            ),
        )
    token = credentials.credentials if credentials else ""

    async def event_generator() -> AsyncIterator[str]:
        async for ev in run_genie_turn(
            db,
            current_user,
            token,
            payload.message,
            conversation_id=payload.conversation_id,
        ):
            yield _format_sse(ev["event"], ev["data"])

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/sync")
async def chat_sync(
    payload: AgentChatRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Non-streaming wrapper over the exact same Genie agent (used by eval scripts & API callers)."""
    settings = get_settings()
    if not settings.resolved_llm_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                f"LLM API key not configured for provider '{settings.resolved_llm_provider}'. "
                "Set GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY, or LLM_API_KEY in .env."
            ),
        )
    token = credentials.credentials if credentials else ""
    done_payload: dict[str, Any] | None = None
    error_message: str | None = None

    async for ev in run_genie_turn(
        db,
        current_user,
        token,
        payload.message,
        conversation_id=payload.conversation_id,
    ):
        if ev["event"] == "done":
            done_payload = ev["data"]
        elif ev["event"] == "error":
            error_message = str(ev["data"].get("message", "Agent error"))

    if error_message is not None:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=error_message)
    assert done_payload is not None
    return done_payload


@router.get("/conversations")
def get_user_conversations(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    convs = list_conversations(db, current_user)
    return {"count": len(convs), "conversations": convs}


@router.get("/conversations/{conversation_id}")
def get_user_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    return get_conversation_detail(db, current_user, conversation_id)


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_user_conversation(
    conversation_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> None:
    delete_conversation(db, current_user, conversation_id)
