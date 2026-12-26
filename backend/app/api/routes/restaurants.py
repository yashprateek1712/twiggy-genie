"""Restaurant search and menu retrieval routes (/api/restaurants/*)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.services import catalog_service

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("")
def search_restaurants_endpoint(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    query: str | None = Query(default=None, description="Restaurant name, cuisine, or dish keyword"),
    city: str | None = Query(default=None, description="City name (defaults to user city; 'all' searches all)"),
    cuisine: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    max_price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0.0, le=5.0),
    max_eta_minutes: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    open_only: bool = Query(default=False),
    respect_user_profile: bool = Query(default=True),
    limit: int = Query(default=20, ge=1, le=50),
) -> dict[str, Any]:
    """Search restaurants matching filters, user diet/allergens, and ETA."""
    effective_city = city if city is not None else current_user.city
    restaurants = catalog_service.search_restaurants(
        db,
        current_user,
        query=query,
        city=effective_city,
        cuisine=cuisine,
        veg_only=veg_only,
        jain_only=jain_only,
        max_price=max_price,
        min_rating=min_rating,
        max_eta_minutes=max_eta_minutes,
        min_spice=min_spice,
        max_spice=max_spice,
        open_only=open_only,
        respect_user_profile=respect_user_profile,
        limit=limit,
    )
    return {"count": len(restaurants), "city": effective_city, "restaurants": restaurants}


@router.get("/{restaurant_id}/menu")
def get_menu_endpoint(
    restaurant_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    query: str | None = Query(default=None),
    veg_only: bool = Query(default=False),
    jain_only: bool = Query(default=False),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    max_spice: int | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, gt=0),
    max_eta_minutes: int | None = Query(default=None, gt=0),
    safe_only: bool = Query(default=False),
) -> dict[str, Any]:
    """Retrieve a restaurant's menu annotated with diet/allergen safety and ETA."""
    return catalog_service.get_restaurant_menu(
        db,
        current_user,
        restaurant_id,
        query=query,
        veg_only=veg_only,
        jain_only=jain_only,
        min_spice=min_spice,
        max_spice=max_spice,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
        safe_only=safe_only,
    )
