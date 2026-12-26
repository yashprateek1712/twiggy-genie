"""Order preview, placement, tracking, cancellation, and lifecycle advance routes (/api/orders/*)."""

from __future__ import annotations

import asyncio
import json
from typing import Annotated, Any, AsyncIterator

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import session as db_session_module
from app.db.session import get_db
from app.models.user import User
from app.schemas.commerce import CancelOrderRequest, PlaceOrderRequest, PreviewOrderRequest
from app.services import order_service

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.post("/preview")
def preview_order_endpoint(
    payload: PreviewOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Preview the current cart and generate a single-use, time-limited confirmation_id."""
    return order_service.preview_order(
        db,
        current_user,
        delivery_address=payload.delivery_address,
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def place_order_endpoint(
    payload: PlaceOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Place an order only after verifying confirmation_id, user ownership, expiry, hash, and high-value gate."""
    return order_service.place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        high_value_confirmed=payload.high_value_confirmed,
        delivery_address=payload.delivery_address,
    )


@router.get("")
def list_orders_endpoint(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, Any]:
    """List orders belonging exclusively to the authenticated user."""
    orders = order_service.list_orders(db, current_user, limit=limit)
    return {"count": len(orders), "orders": orders}


@router.get("/{order_id}")
def track_order_endpoint(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Track status and timeline of an owned order."""
    return order_service.track_order(db, current_user, order_id)


@router.post("/{order_id}/cancel")
def cancel_order_endpoint(
    order_id: str,
    payload: CancelOrderRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Cancel an owned order while still in PLACED or ACCEPTED status."""
    return order_service.cancel_order(db, current_user, order_id, reason=payload.reason)


@router.post("/{order_id}/advance")
def advance_order_endpoint(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Advance an owned order one step (PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED)."""
    return order_service.advance_order_status(db, current_user, order_id)


@router.get("/{order_id}/events")
async def stream_order_events(
    order_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    max_events: int = Query(default=20, ge=1, le=100),
    poll_seconds: float = Query(default=2.0, ge=0.2, le=10.0),
) -> StreamingResponse:
    """Stream live order lifecycle updates via Server-Sent Events (SSE)."""
    # Verify ownership before opening the stream
    initial = order_service.track_order(db, current_user, order_id)
    terminal = {"DELIVERED", "CANCELLED"}

    async def event_gen() -> AsyncIterator[str]:
        last_status = initial["status"]
        yield f"event: order_status\ndata: {json.dumps(initial)}\n\n"
        if last_status in terminal:
            return

        for _ in range(max_events - 1):
            await asyncio.sleep(poll_seconds)
            with db_session_module.SessionLocal() as poll_db:
                try:
                    snap = order_service.track_order(poll_db, current_user, order_id)
                except Exception:
                    return
            if snap["status"] != last_status:
                last_status = snap["status"]
                yield f"event: order_status\ndata: {json.dumps(snap)}\n\n"
            else:
                yield ": keepalive\n\n"
            if last_status in terminal:
                return

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
