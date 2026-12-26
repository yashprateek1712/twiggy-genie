"""Idempotent dataset importer for twiggy_genie_v1 (120 restaurants, 3,000 dishes).

Usage (from backend/ directory):
    python -m scripts.seed_db
    python -m scripts.seed_db --dataset-dir /path/to/twiggy_genie_v1
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

# Allow running directly as `python scripts/seed_db.py` as well as `python -m scripts.seed_db`
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.core.config import get_settings  # noqa: E402
from app.core.constants import VALID_DISH_VEG_TYPES, default_coords_for_city, normalize_allergens  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.cart import Cart  # noqa: E402
from app.models.dish import Dish  # noqa: E402
from app.models.restaurant import Restaurant  # noqa: E402
from app.models.user import User  # noqa: E402

logger = logging.getLogger(__name__)


def _load_json(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Required dataset file not found: {path}")
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON array in {path}, got {type(data).__name__}.")
    return data


def seed_database(db: Session, dataset_dir: Path) -> dict[str, int]:
    """Upsert all restaurants and dishes preserving original competition IDs."""
    restaurants_raw = _load_json(dataset_dir / "restaurants.json")
    dishes_raw = _load_json(dataset_dir / "dishes.json")

    restaurant_ids: set[str] = set()
    for row in restaurants_raw:
        rid = str(row["id"]).strip()
        restaurant_ids.add(rid)
        restaurant = Restaurant(
            id=rid,
            name=str(row["name"]).strip(),
            city=str(row["city"]).strip(),
            cuisine=str(row["cuisine"]).strip(),
            # Preserved verbatim as UNTRUSTED data so prompt-injection defenses are testable
            description=str(row.get("description", "")),
            lat=float(row["lat"]),
            lng=float(row["lng"]),
            rating=float(row["rating"]),
            open_hours=str(row["open_hours"]).strip(),
            is_open=bool(row["is_open"]),
            price_band=int(row["price_band"]),
        )
        db.merge(restaurant)

    # Flush restaurants first so foreign keys on dishes always pass
    db.flush()

    for row in dishes_raw:
        rid = str(row["restaurant_id"]).strip()
        if rid not in restaurant_ids:
            raise ValueError(f"Dish {row['id']} references unknown restaurant_id '{rid}'.")
        veg_type = str(row["veg_type"]).strip().lower()
        if veg_type not in VALID_DISH_VEG_TYPES:
            raise ValueError(f"Dish {row['id']} has invalid veg_type '{veg_type}'.")

        dish = Dish(
            id=str(row["id"]).strip(),
            restaurant_id=rid,
            name=str(row["name"]).strip(),
            veg_type=veg_type,
            jain_friendly=bool(row["jain_friendly"]),
            spice_level=int(row["spice_level"]),
            allergens=normalize_allergens(list(row.get("allergens") or [])),
            price=int(row["price"]),
            prep_minutes=int(row["prep_minutes"]),
            rating=float(row["rating"]),
        )
        db.merge(dish)

    db.commit()

    restaurant_count = db.scalar(select(func.count(Restaurant.id))) or 0
    open_count = db.scalar(select(func.count(Restaurant.id)).where(Restaurant.is_open.is_(True))) or 0
    dish_count = db.scalar(select(func.count(Dish.id))) or 0

    summary = {
        "restaurants_loaded": len(restaurants_raw),
        "dishes_loaded": len(dishes_raw),
        "restaurants_in_db": restaurant_count,
        "restaurants_open": open_count,
        "restaurants_closed": restaurant_count - open_count,
        "dishes_in_db": dish_count,
    }
    logger.info("Seed complete: %s", summary)
    return summary


def ensure_demo_user(db: Session) -> str:
    """Idempotently create a local demo account for manual testing (never called in prod)."""
    demo_email = "demo@example.com"
    existing = db.scalar(select(User).where(User.email == demo_email))
    if existing is not None:
        return demo_email

    lat, lng = default_coords_for_city("Bengaluru")
    demo = User(
        email=demo_email,
        full_name="Twiggy Demo User",
        password_hash=hash_password("TwiggyDemo@123"),
        diet="veg",
        allergens=["peanut"],
        city="Bengaluru",
        address="Indiranagar 100 Feet Road, Bengaluru",
        lat=lat,
        lng=lng,
        default_budget=500,
        is_eval_user=False,
    )
    db.add(demo)
    db.flush()
    db.add(Cart(user_id=demo.id))
    db.commit()
    logger.info("Created local demo user: %s", demo_email)
    return demo_email


def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)

    parser = argparse.ArgumentParser(description="Seed Twiggy Genie DB from twiggy_genie_v1 JSON files.")
    parser.add_argument(
        "--dataset-dir",
        type=Path,
        default=settings.dataset_path,
        help="Path to extracted twiggy_genie_v1 directory.",
    )
    parser.add_argument(
        "--with-demo-user",
        action="store_true",
        help="Also create local test account demo@example.com / TwiggyDemo@123.",
    )
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        summary = seed_database(db, args.dataset_dir)
        if args.with_demo_user:
            summary["demo_user"] = ensure_demo_user(db)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
