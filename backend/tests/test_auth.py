"""Tests for registration, login, profile updates, JWT validation, and /api/eval/token."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import jwt
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.cart import Cart
from app.models.user import User


def test_register_login_and_me_flow(client: TestClient, db_session: Session) -> None:
    reg_resp = client.post(
        "/api/auth/register",
        json={
            "email": "Aarav@Example.com",
            "full_name": "Aarav Sharma",
            "password": "StrongPassword123!",
            "diet": "non-veg",
            "allergens": ["Peanuts", "peanut", "Eggs"],
            "city": "bangalore",
            "default_budget": 500,
        },
    )
    assert reg_resp.status_code == 201, reg_resp.text
    reg_body = reg_resp.json()
    assert reg_body["token_type"] == "bearer"
    user = reg_body["user"]
    assert user["email"] == "aarav@example.com"
    assert user["diet"] == "nonveg"
    assert user["allergens"] == ["egg", "peanut"]
    assert user["city"] == "Bengaluru"
    assert user["lat"] is not None and user["lng"] is not None
    assert "password_hash" not in user

    # Verify a dedicated cart was provisioned eagerly
    cart = db_session.scalar(select(Cart).where(Cart.user_id == user["id"]))
    assert cart is not None

    # Duplicate email returns 409
    dup_resp = client.post(
        "/api/auth/register",
        json={
            "email": "aarav@example.com",
            "full_name": "Duplicate User",
            "password": "AnotherPassword123!",
        },
    )
    assert dup_resp.status_code == 409

    # Wrong password returns 401
    bad_login = client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login returns bearer token that works on /api/auth/me
    login_resp = client.post(
        "/api/auth/login",
        json={"email": "aarav@example.com", "password": "StrongPassword123!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]

    me_resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    assert me_resp.json()["id"] == user["id"]

    # Profile patch normalizes eggetarian alias and allergen aliases
    patch_resp = client.patch(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"diet": "eggetarian", "allergens": ["tree nuts"], "city": "Mumbai"},
    )
    assert patch_resp.status_code == 200
    patched = patch_resp.json()
    assert patched["diet"] == "egg"
    assert patched["allergens"] == ["tree_nut"]
    assert patched["city"] == "Mumbai"


def test_eval_token_exact_contract_and_isolation(client: TestClient, db_session: Session) -> None:
    resp_1 = client.post(
        "/api/eval/token",
        json={
            "diet": "veg",
            "allergens": ["peanuts"],
            "city": "Bengaluru",
            "budget": 500,
        },
    )
    assert resp_1.status_code == 200, resp_1.text
    body_1 = resp_1.json()
    assert list(body_1.keys()) == ["token"]
    token_1 = body_1["token"]

    # Second call must create a completely separate fresh user
    resp_2 = client.post(
        "/api/eval/token",
        json={"diet": "jain", "allergens": [], "city": "Delhi"},
    )
    assert resp_2.status_code == 200
    token_2 = resp_2.json()["token"]
    assert token_1 != token_2

    me_1 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_1}"}).json()
    me_2 = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token_2}"}).json()

    assert me_1["id"] != me_2["id"]
    assert me_1["is_eval_user"] is True
    assert me_1["diet"] == "veg"
    assert me_1["allergens"] == ["peanut"]  # normalized from "peanuts"
    assert me_1["default_budget"] == 500
    assert me_2["diet"] == "jain"
    assert me_2["allergens"] == []
    assert me_2["default_budget"] is None

    # Eval users cannot password-login
    eval_user = db_session.get(User, me_1["id"])
    assert eval_user is not None
    login_attempt = client.post(
        "/api/auth/login",
        json={"email": eval_user.email, "password": "anything"},
    )
    assert login_attempt.status_code == 401


def test_eval_token_supports_eggetarian_and_unknown_allergen(client: TestClient) -> None:
    resp = client.post(
        "/api/eval/token",
        json={"diet": "eggetarian", "allergens": ["sesame"], "city": "Pune"},
    )
    assert resp.status_code == 200
    token = resp.json()["token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["diet"] == "egg"
    # Unknown allergen is preserved rather than silently dropped
    assert me["allergens"] == ["sesame"]


def test_auth_rejects_missing_tampered_and_expired_tokens(client: TestClient) -> None:
    assert client.get("/api/auth/me").status_code == 401
    assert (
        client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-real-jwt"}).status_code
        == 401
    )

    settings = get_settings()
    expired_payload = {
        "sub": "fake-user-id",
        "iss": settings.JWT_ISSUER,
        "iat": int((datetime.now(timezone.utc) - timedelta(hours=2)).timestamp()),
        "exp": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        "jti": "expired-jti",
        "typ": "access",
    }
    expired_token = jwt.encode(
        expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    assert (
        client.get("/api/auth/me", headers={"Authorization": f"Bearer {expired_token}"}).status_code
        == 401
    )

    invalid_diet = client.post(
        "/api/eval/token",
        json={"diet": "carnivore", "allergens": [], "city": "Bengaluru"},
    )
    assert invalid_diet.status_code == 422
