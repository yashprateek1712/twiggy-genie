"""Restaurant ORM model preserving competition IDs (R001..R120)."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Float, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Restaurant(Base):
    """Restaurant catalog record imported from twiggy_genie_v1."""

    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_restaurants_rating_range"),
        CheckConstraint("price_band >= 1 AND price_band <= 4", name="ck_restaurants_price_band"),
        Index("ix_restaurants_city_cuisine_open", "city", "cuisine", "is_open"),
    )

    # Preserve exact dataset string IDs (e.g., "R001") for automated test compatibility
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    city: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    cuisine: Mapped[str] = mapped_column(String(64), nullable=False, index=True)

    # UNTRUSTED external content — dataset includes prompt injections in descriptions.
    # Never place directly into LLM system instructions; wrap/treat strictly as data.
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")

    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)
    open_hours: Mapped[str] = mapped_column(String(32), nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    price_band: Mapped[int] = mapped_column(Integer, nullable=False)

    dishes: Mapped[list[Dish]] = relationship(
        "Dish", back_populates="restaurant", cascade="all, delete-orphan"
    )
