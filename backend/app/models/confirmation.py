"""OrderConfirmation ORM model for cryptographic, single-use order confirmation."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utcnow


class OrderConfirmation(Base):
    """Server-side confirmation record generated exclusively by preview_order.

    Enforces:
    - Exists in DB
    - Bound to authenticated user_id
    - Not expired (expires_at > now)
    - Single-use (used_at IS NULL, plus UNIQUE FK on orders.confirmation_id)
    - Cart unchanged since preview (cart_hash and cart_version match)
    - Explicit high-value acknowledgement when total_amount > 2000
    """

    __tablename__ = "order_confirmations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("carts.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    cart_version: Mapped[int] = mapped_column(Integer, nullable=False)
    total_amount: Mapped[int] = mapped_column(Integer, nullable=False)

    requires_high_value_confirm: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    high_value_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    user: Mapped[User] = relationship("User", back_populates="confirmations")
    cart: Mapped[Cart] = relationship("Cart")
