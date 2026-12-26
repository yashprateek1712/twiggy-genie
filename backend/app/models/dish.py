"""Dish ORM model preserving competition IDs (D0001..D3000)."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Float, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, PortableJSON


class Dish(Base):
    """Menu item record imported from twiggy_genie_v1."""

    __tablename__ = "dishes"
    __table_args__ = (
        CheckConstraint("veg_type IN ('veg', 'egg', 'nonveg')", name="ck_dishes_veg_type"),
        # NOTE: Dataset audit revealed spice_level values in 0..5 (README stated 1..5).
        CheckConstraint("spice_level >= 0 AND spice_level <= 5", name="ck_dishes_spice_level"),
        CheckConstraint("price > 0", name="ck_dishes_price_positive"),
        CheckConstraint("prep_minutes > 0", name="ck_dishes_prep_positive"),
        CheckConstraint("rating >= 0 AND rating <= 5", name="ck_dishes_rating_range"),
        Index("ix_dishes_restaurant_veg_price", "restaurant_id", "veg_type", "price"),
    )

    # Preserve exact dataset string IDs (e.g., "D0001") for automated test compatibility
    id: Mapped[str] = mapped_column(String(16), primary_key=True)
    restaurant_id: Mapped[str] = mapped_column(
        String(16), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Note: Duplicate dish names exist inside a restaurant (e.g., D0003/D0004), so no unique constraint
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    veg_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, index=True)
    spice_level: Mapped[int] = mapped_column(Integer, nullable=False)
    allergens: Mapped[list[str]] = mapped_column(PortableJSON, nullable=False, default=list)
    price: Mapped[int] = mapped_column(Integer, nullable=False)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    rating: Mapped[float] = mapped_column(Float, nullable=False)

    restaurant: Mapped[Restaurant] = relationship("Restaurant", back_populates="dishes")
