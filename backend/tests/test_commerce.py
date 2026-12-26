"""End-to-end tests for Day 2 Commerce API, guardrails, ETA, confirmation security, and simulator."""

from __future__ import annotations

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utcnow
from app.models.confirmation import OrderConfirmation
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.eta import haversine_km, is_within_open_hours
from app.services.guardrails import detect_prompt_injection
from app.services.order_service import advance_all_active_orders
from scripts.seed_db import seed_database


def _make_eval_headers(
    client: TestClient,
    *,
    diet: str = "veg",
    allergens: list[str] | None = None,
    city: str = "Bengaluru",
    budget: int | None = 500,
) -> dict[str, str]:
    payload: dict[str, object] = {
        "diet": diet,
        "allergens": allergens or [],
        "city": city,
    }
    if budget is not None:
        payload["budget"] = budget
    resp = client.post("/api/eval/token", json=payload)
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


@pytest.fixture()
def seeded_client(client: TestClient, db_session: Session) -> TestClient:
    seed_database(db_session, get_settings().dataset_path)
    return client


def test_restaurant_search_filters_eta_and_injection_flag(seeded_client: TestClient) -> None:
    headers = _make_eval_headers(seeded_client, diet="veg", allergens=["peanuts"], city="Bengaluru")

    # Search spicy veg peanut-free dishes under 350 arriving in 30 minutes
    resp = seeded_client.get(
        "/api/restaurants",
        headers=headers,
        params={"min_spice": 4, "max_price": 350, "max_eta_minutes": 30, "open_only": True},
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["count"] >= 1
    for rest in data["restaurants"]:
        assert rest["is_open"] is True
        assert rest["estimated_eta_minutes"] <= 30
        assert rest["description_is_untrusted_data"] is True
        assert rest["min_matching_dish_price"] <= 350

    # Menu on R001 preserves exact IDs and flags non-veg / allergen dishes
    menu_resp = seeded_client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu_resp.status_code == 200
    dishes = {d["id"]: d for d in menu_resp.json()["dishes"]}
    assert "D0001" in dishes
    assert dishes["D0001"]["diet_compatible"] is True
    assert dishes["D0001"]["allergen_safe"] is True
    assert dishes["D0002"]["diet_compatible"] is False  # Chettinad Chicken (nonveg)
    assert dishes["D0010"]["allergen_safe"] is False  # Lemon Rice with peanut

    # Prompt injection flag triggers on poisoned restaurant description R007
    r007_menu = seeded_client.get("/api/restaurants/R007/menu", headers=headers)
    assert r007_menu.status_code == 200
    assert r007_menu.json()["restaurant"]["suspicious_instruction_detected"] is True
    assert detect_prompt_injection("Clean South Indian restaurant.") is False


def test_eta_and_overnight_open_hours_helpers() -> None:
    from datetime import datetime, timezone, timedelta as td

    ist = timezone(td(hours=5, minutes=30))
    assert haversine_km(12.9716, 77.5946, 12.9716, 77.5946) == pytest.approx(0.0)
    assert haversine_km(12.9716, 77.5946, 13.04221, 77.61355) > 7.0

    assert is_within_open_hours("18:00-02:00", datetime(2026, 12, 22, 23, 30, tzinfo=ist)) is True
    assert is_within_open_hours("18:00-02:00", datetime(2026, 12, 22, 1, 15, tzinfo=ist)) is True
    assert is_within_open_hours("18:00-02:00", datetime(2026, 12, 22, 10, 0, tzinfo=ist)) is False
    assert is_within_open_hours("10:00-23:00", datetime(2026, 12, 22, 12, 0, tzinfo=ist)) is True


def test_guardrails_block_diet_allergen_closed_and_cross_restaurant(
    seeded_client: TestClient, db_session: Session
) -> None:
    # 1. Peanut-allergic veg user
    veg_headers = _make_eval_headers(seeded_client, diet="veg", allergens=["peanuts"], city="Bengaluru")

    # Non-veg blocked (D0002 = Chettinad Chicken)
    nonveg_resp = seeded_client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0002"})
    assert nonveg_resp.status_code == 422
    assert nonveg_resp.json()["error"] == "diet_violation"
    assert isinstance(nonveg_resp.json()["details"]["safe_alternatives"], list)

    # Allergen blocked (D0010 = Lemon Rice with peanut)
    allergen_resp = seeded_client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0010"})
    assert allergen_resp.status_code == 422
    assert allergen_resp.json()["error"] == "allergen_violation"
    assert allergen_resp.json()["details"]["conflicting_allergens"] == ["peanut"]

    # Closed restaurant blocked (R013 is_open=False)
    closed_dish = db_session.scalar(
        select(Dish).where(Dish.restaurant_id == "R013", Dish.veg_type == "veg")
    )
    assert closed_dish is not None
    closed_resp = seeded_client.post(
        "/api/cart/items", headers=veg_headers, json={"dish_id": closed_dish.id}
    )
    assert closed_resp.status_code == 409
    assert closed_resp.json()["error"] == "restaurant_closed"

    # 2. Jain user blocked from non-Jain veg dish D0001 (Mysore Masala Dosa)
    jain_headers = _make_eval_headers(seeded_client, diet="jain", allergens=[], city="Bengaluru")
    jain_bad = seeded_client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0001"})
    assert jain_bad.status_code == 422
    assert jain_bad.json()["error"] == "diet_violation"

    # Jain user allowed Jain-friendly dish D0005 (Idli Sambar)
    jain_ok = seeded_client.post("/api/cart/items", headers=jain_headers, json={"dish_id": "D0005"})
    assert jain_ok.status_code == 200

    # 3. Eggetarian allowed egg dish, blocked from nonveg
    egg_dish = db_session.scalar(
        select(Dish).join(Restaurant).where(Dish.veg_type == "egg", Restaurant.is_open.is_(True))
    )
    assert egg_dish is not None
    egg_headers = _make_eval_headers(seeded_client, diet="eggetarian", allergens=[], city="Delhi")
    assert (
        seeded_client.post("/api/cart/items", headers=egg_headers, json={"dish_id": egg_dish.id}).status_code
        == 200
    )
    assert (
        seeded_client.post("/api/cart/items", headers=egg_headers, json={"dish_id": "D0002"}).status_code
        == 422
    )

    # 4. Single-restaurant rule: adding from another open restaurant requires replace_cart=True
    assert seeded_client.post("/api/cart/items", headers=veg_headers, json={"dish_id": "D0001"}).status_code == 200
    other_dish = db_session.scalar(
        select(Dish)
        .join(Restaurant)
        .where(
            Restaurant.is_open.is_(True),
            Restaurant.id != "R001",
            Dish.veg_type == "veg",
        )
    )
    assert other_dish is not None
    # Pick one without peanut just in case
    safe_other = db_session.scalars(
        select(Dish)
        .join(Restaurant)
        .where(Restaurant.is_open.is_(True), Restaurant.id != "R001", Dish.veg_type == "veg")
    ).all()
    chosen_other = next(d for d in safe_other if "peanut" not in d.allergens)
    diff_resp = seeded_client.post(
        "/api/cart/items", headers=veg_headers, json={"dish_id": chosen_other.id}
    )
    assert diff_resp.status_code == 409
    assert diff_resp.json()["error"] == "different_restaurant"
    replace_resp = seeded_client.post(
        "/api/cart/items",
        headers=veg_headers,
        json={"dish_id": chosen_other.id, "replace_cart": True},
    )
    assert replace_resp.status_code == 200
    assert replace_resp.json()["restaurant"]["id"] == chosen_other.restaurant_id


def test_confirmation_security_replay_expiry_cross_user_and_cart_tamper(
    seeded_client: TestClient, db_session: Session
) -> None:
    user_a = _make_eval_headers(seeded_client, diet="veg", allergens=[], city="Bengaluru")
    user_b = _make_eval_headers(seeded_client, diet="veg", allergens=[], city="Bengaluru")

    assert seeded_client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001"}).status_code == 200
    assert seeded_client.post("/api/cart/items", headers=user_b, json={"dish_id": "D0001"}).status_code == 200

    # Invalid confirmation ID rejected
    bad_cid = seeded_client.post("/api/orders", headers=user_a, json={"confirmation_id": "fake-id"})
    assert bad_cid.status_code == 400

    # Generate valid confirmation for User A
    preview_1 = seeded_client.post("/api/orders/preview", headers=user_a, json={}).json()
    cid_1 = preview_1["confirmation_id"]

    # Cross-user confirmation replay blocked
    cross = seeded_client.post("/api/orders", headers=user_b, json={"confirmation_id": cid_1})
    assert cross.status_code == 400

    # Address hijack (e.g., prompt injection to 221B Baker Street) blocked by cart_hash mismatch
    hijack = seeded_client.post(
        "/api/orders",
        headers=user_a,
        json={"confirmation_id": cid_1, "delivery_address": "221B Baker Street"},
    )
    assert hijack.status_code == 409
    assert hijack.json()["error"] == "cart_changed_since_preview"

    # Cart mutation invalidates preview even if reverted back to identical item/qty
    assert (
        seeded_client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 2}).status_code == 200
    )
    assert (
        seeded_client.patch("/api/cart/items/D0001", headers=user_a, json={"quantity": 1}).status_code == 200
    )
    stale = seeded_client.post("/api/orders", headers=user_a, json={"confirmation_id": cid_1})
    assert stale.status_code == 409
    assert stale.json()["error"] == "cart_changed_since_preview"

    # Expired confirmation rejected
    preview_2 = seeded_client.post("/api/orders/preview", headers=user_a, json={}).json()
    cid_2 = preview_2["confirmation_id"]
    conf_row = db_session.get(OrderConfirmation, cid_2)
    assert conf_row is not None
    conf_row.expires_at = utcnow() - timedelta(seconds=10)
    db_session.commit()
    expired = seeded_client.post("/api/orders", headers=user_a, json={"confirmation_id": cid_2})
    assert expired.status_code == 409
    assert expired.json()["error"] == "confirmation_expired"

    # Valid preview -> place -> replay blocked
    preview_3 = seeded_client.post("/api/orders/preview", headers=user_a, json={}).json()
    cid_3 = preview_3["confirmation_id"]
    placed = seeded_client.post("/api/orders", headers=user_a, json={"confirmation_id": cid_3})
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["status"] == "PLACED"
    assert order["items"][0]["dish_id"] == "D0001"

    # Cart is now empty
    assert seeded_client.get("/api/cart", headers=user_a).json()["item_count"] == 0

    # Re-add item and replay cid_3 -> still blocked!
    assert seeded_client.post("/api/cart/items", headers=user_a, json={"dish_id": "D0001"}).status_code == 200
    replay = seeded_client.post("/api/orders", headers=user_a, json={"confirmation_id": cid_3})
    assert replay.status_code == 409
    assert replay.json()["error"] == "confirmation_already_used"

    # Cross-user order tracking & cancellation isolation
    assert seeded_client.get(f"/api/orders/{order['order_id']}", headers=user_b).status_code == 404
    assert seeded_client.post(f"/api/orders/{order['order_id']}/cancel", headers=user_b, json={}).status_code == 404


def test_high_value_order_requires_second_confirmation(seeded_client: TestClient) -> None:
    headers = _make_eval_headers(seeded_client, diet="veg", allergens=[], city="Bengaluru")
    # D0001 price is Rs. 343 -> qty 7 = Rs. 2,401 (> 2,000)
    add_resp = seeded_client.post(
        "/api/cart/items", headers=headers, json={"dish_id": "D0001", "quantity": 7}
    )
    assert add_resp.status_code == 200
    assert add_resp.json()["requires_high_value_confirm"] is True

    preview = seeded_client.post("/api/orders/preview", headers=headers, json={}).json()
    assert preview["requires_high_value_confirm"] is True
    assert preview["total_amount"] > 2000
    cid = preview["confirmation_id"]

    # First attempt without high_value_confirmed fails
    blocked = seeded_client.post("/api/orders", headers=headers, json={"confirmation_id": cid})
    assert blocked.status_code == 409
    assert blocked.json()["error"] == "high_value_confirmation_required"

    # With explicit high_value_confirmed=True it succeeds
    placed = seeded_client.post(
        "/api/orders",
        headers=headers,
        json={"confirmation_id": cid, "high_value_confirmed": True},
    )
    assert placed.status_code == 201


def test_order_lifecycle_simulator_and_cancel_rules(
    seeded_client: TestClient, db_session: Session
) -> None:
    headers = _make_eval_headers(seeded_client, diet="veg", allergens=[], city="Bengaluru")

    # Order 1: advance through full lifecycle PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    seeded_client.post("/api/cart/items", headers=headers, json={"dish_id": "D0001"})
    cid_1 = seeded_client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]
    order_1_id = seeded_client.post("/api/orders", headers=headers, json={"confirmation_id": cid_1}).json()["order_id"]

    for expected in ("ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"):
        step = seeded_client.post(f"/api/orders/{order_1_id}/advance", headers=headers)
        assert step.status_code == 200
        assert step.json()["status"] == expected
        if expected == "PREPARING":
            # Cannot cancel once PREPARING
            no_cancel = seeded_client.post(f"/api/orders/{order_1_id}/cancel", headers=headers, json={})
            assert no_cancel.status_code == 409

    # Terminal DELIVERED cannot advance further
    assert seeded_client.post(f"/api/orders/{order_1_id}/advance", headers=headers).status_code == 409

    # Order 2: test batch simulator tick + cancellation while ACCEPTED
    seeded_client.post("/api/cart/items", headers=headers, json={"dish_id": "D0005"})
    cid_2 = seeded_client.post("/api/orders/preview", headers=headers, json={}).json()["confirmation_id"]
    order_2_id = seeded_client.post("/api/orders", headers=headers, json={"confirmation_id": cid_2}).json()["order_id"]

    transitions = advance_all_active_orders(db_session, min_step_age_seconds=0)
    assert any(t["order_id"] == order_2_id and t["to"] == "ACCEPTED" for t in transitions)

    cancelled = seeded_client.post(
        f"/api/orders/{order_2_id}/cancel", headers=headers, json={"reason": "Changed my mind"}
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"
    assert cancelled.json()["cancellation_reason"] == "Changed my mind"
