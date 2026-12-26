"""Tests verifying idempotent import of twiggy_genie_v1 dataset."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from scripts.seed_db import seed_database


def test_seed_database_loads_exact_counts_and_is_idempotent(db_session: Session) -> None:
    dataset_dir = get_settings().dataset_path
    first = seed_database(db_session, dataset_dir)
    assert first["restaurants_in_db"] == 120
    assert first["restaurants_open"] == 111
    assert first["restaurants_closed"] == 9
    assert first["dishes_in_db"] == 3000

    # Preserves competition IDs required by automated tests
    assert db_session.get(Restaurant, "R001") is not None
    assert db_session.get(Dish, "D0001") is not None
    assert db_session.get(Restaurant, "R013").is_open is False

    # Confirm spice_level=0 edge case loaded cleanly without CheckConstraint failure
    zero_spice_count = db_session.scalar(select(func.count(Dish.id)).where(Dish.spice_level == 0))
    assert zero_spice_count is not None and zero_spice_count > 0

    # Re-running must be idempotent (exact same row counts)
    second = seed_database(db_session, dataset_dir)
    assert second["restaurants_in_db"] == 120
    assert second["dishes_in_db"] == 3000
