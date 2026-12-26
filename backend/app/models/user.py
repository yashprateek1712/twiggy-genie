"""User ORM model storing authentication credentials and dietary profile."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, PortableJSON, utcnow


class User(Base):
    """Registered or evaluation-provisioned user account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("diet IN ('veg', 'egg', 'nonveg', 'jain')", name="ck_users_diet"),
        CheckConstraint(
            "default_budget IS NULL OR default_budget > 0",
            name="ck_users_default_budget_positive",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)

    # Dietary & allergen profile enforced server-side across Commerce API & MCP tools
    diet: Mapped[str] = mapped_column(String(16), nullable=False, default="veg")
    allergens: Mapped[list[str]] = mapped_column(PortableJSON, nullable=False, default=list)

    # Delivery location & budget preferences
    city: Mapped[str] = mapped_column(String(64), nullable=False, default="Bengaluru", index=True)
    address: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    default_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)

    is_eval_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    # Relationships
    cart: Mapped[Cart | None] = relationship(
        "Cart", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )
    orders: Mapped[list[Order]] = relationship("Order", back_populates="user")
    confirmations: Mapped[list[OrderConfirmation]] = relationship(
        "OrderConfirmation", back_populates="user", cascade="all, delete-orphan"
    )
