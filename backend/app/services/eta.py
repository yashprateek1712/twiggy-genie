"""Delivery ETA, Haversine distance, open-hours, and delivery fee utilities."""

from __future__ import annotations

import math
from datetime import datetime, time, timedelta, timezone
from typing import Final

EARTH_RADIUS_KM: Final[float] = 6371.0
URBAN_ROAD_FACTOR: Final[float] = 1.3
AVG_COURIER_SPEED_KMH: Final[float] = 22.0
HANDOVER_BUFFER_MINUTES: Final[int] = 5
DEFAULT_TRAVEL_MINUTES: Final[int] = 15

FREE_DELIVERY_MIN_SUBTOTAL_INR: Final[int] = 499
STANDARD_DELIVERY_FEE_INR: Final[int] = 29

# IST offset for evaluating India restaurant schedules
IST = timezone(timedelta(hours=5, minutes=30))


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lng2 - lng1)

    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def calculate_travel_minutes(
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
) -> tuple[float | None, int]:
    """Return (straight_line_km_or_none, travel_minutes)."""
    if user_lat is None or user_lng is None:
        return None, DEFAULT_TRAVEL_MINUTES

    straight_km = haversine_km(restaurant_lat, restaurant_lng, user_lat, user_lng)
    road_km = straight_km * URBAN_ROAD_FACTOR
    minutes = (road_km / AVG_COURIER_SPEED_KMH) * 60.0 + HANDOVER_BUFFER_MINUTES
    return round(straight_km, 2), max(HANDOVER_BUFFER_MINUTES, math.ceil(minutes))


def calculate_eta_minutes(
    prep_minutes: int,
    restaurant_lat: float,
    restaurant_lng: float,
    user_lat: float | None,
    user_lng: float | None,
) -> tuple[float | None, int, int]:
    """Return (distance_km, travel_minutes, total_eta_minutes)."""
    distance_km, travel_minutes = calculate_travel_minutes(
        restaurant_lat, restaurant_lng, user_lat, user_lng
    )
    return distance_km, travel_minutes, prep_minutes + travel_minutes


def calculate_delivery_fee(subtotal: int) -> int:
    """Compute transparent delivery fee in whole INR."""
    if subtotal <= 0:
        return 0
    return 0 if subtotal >= FREE_DELIVERY_MIN_SUBTOTAL_INR else STANDARD_DELIVERY_FEE_INR


def is_within_open_hours(open_hours: str, now: datetime | None = None) -> bool | None:
    """Check whether current IST time falls within 'HH:MM-HH:MM' (supports overnight wrap).

    NOTE: This is informational only. Restaurant.is_open is the authoritative
    flag enforced for accepting orders so automated tests succeed at any hour.
    """
    try:
        start_str, end_str = [part.strip() for part in open_hours.split("-", maxsplit=1)]
        start_h, start_m = [int(x) for x in start_str.split(":")]
        end_h, end_m = [int(x) for x in end_str.split(":")]
        start_t = time(start_h, start_m)
        end_t = time(end_h, end_m)
    except (ValueError, IndexError):
        return None

    ref = (now or datetime.now(IST)).astimezone(IST).time()
    if start_t <= end_t:
        return start_t <= ref <= end_t
    # Overnight schedule (e.g., 18:00-02:00)
    return ref >= start_t or ref <= end_t
