"""End-to-end tests for the remote Streamable HTTP MCP server (/mcp) using the real MCP v2 client."""

from __future__ import annotations

import asyncio
import json
import socket
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any

import httpx2
import pytest
import uvicorn
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import get_settings
from app.db import session as db_session_module
from app.db.base import Base
from app.main import create_app
from app.models.dish import Dish
from scripts.seed_db import seed_database

EXPECTED_TOOLS = {
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
}


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _parse_tool_result(result: Any) -> dict[str, Any]:
    if result.structured_content is not None:
        return dict(result.structured_content)
    assert result.content, "Expected tool result content"
    return json.loads(result.content[0].text)


def _extract_error(result: Any) -> dict[str, Any]:
    assert result.is_error is True, f"Expected tool error, got: {result}"
    text = result.content[0].text
    # mcp v2 prefixes ToolError messages with "Error executing tool <name>: "
    json_start = text.find("{")
    assert json_start != -1, f"Expected JSON error payload, got: {text!r}"
    return json.loads(text[json_start:])


@pytest.fixture()
def live_mcp_server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[str, None, None]:
    """Boot a real Uvicorn server backed by an isolated seeded SQLite DB on an ephemeral port."""
    db_file = tmp_path / "mcp_test.db"
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_conn, _conn_record) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    test_session_local = sessionmaker(
        bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    monkeypatch.setattr(db_session_module, "engine", test_engine)
    monkeypatch.setattr(db_session_module, "SessionLocal", test_session_local)

    Base.metadata.create_all(bind=test_engine)
    with test_session_local() as db:
        seed_database(db, get_settings().dataset_path)

    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    config = uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)

    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    deadline = time.time() + 10.0
    while time.time() < deadline:
        try:
            resp = httpx2.get(f"{base_url}/health", timeout=0.5)
            if resp.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    else:
        server.should_exit = True
        thread.join(timeout=5)
        raise RuntimeError("Live MCP test server failed to become ready.")

    try:
        yield base_url
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        test_engine.dispose()


def _issue_token(base_url: str, *, diet: str, allergens: list[str], city: str = "Bengaluru") -> str:
    resp = httpx2.post(
        f"{base_url}/api/eval/token",
        json={"diet": diet, "allergens": allergens, "city": city, "budget": 500},
        timeout=5.0,
    )
    assert resp.status_code == 200, resp.text
    return str(resp.json()["token"])


def test_mcp_rejects_unauthenticated_and_invalid_tokens(live_mcp_server: str) -> None:
    mcp_url = f"{live_mcp_server}/mcp"

    # Missing token must return 401 directly (never 307 redirect or 200)
    no_auth = httpx2.post(
        mcp_url,
        headers={"Accept": "application/json, text/event-stream"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        follow_redirects=False,
        timeout=5.0,
    )
    assert no_auth.status_code == 401

    # Invalid bearer token must return 401
    bad_auth = httpx2.post(
        mcp_url,
        headers={
            "Authorization": "Bearer totally-invalid-token",
            "Accept": "application/json, text/event-stream",
        },
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        follow_redirects=False,
        timeout=5.0,
    )
    assert bad_auth.status_code == 401


def test_mcp_full_authenticated_workflow_and_security(live_mcp_server: str) -> None:
    token_a = _issue_token(live_mcp_server, diet="veg", allergens=["peanuts"], city="Bengaluru")
    token_b = _issue_token(live_mcp_server, diet="veg", allergens=[], city="Bengaluru")

    with db_session_module.SessionLocal() as db:
        closed_dish = db.scalar(
            select(Dish).where(Dish.restaurant_id == "R013", Dish.veg_type == "veg")
        )
        assert closed_dish is not None
        closed_dish_id = closed_dish.id

    mcp_url = f"{live_mcp_server}/mcp"

    async def _run() -> None:
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {token_a}"}, timeout=15.0
        ) as http_a:
            async with streamable_http_client(mcp_url, http_client=http_a) as (read_a, write_a):
                async with ClientSession(read_a, write_a) as session_a:
                    await session_a.initialize()

                    # 1. Exact 8 tools with input & output schemas
                    tools_result = await session_a.list_tools()
                    tool_names = {t.name for t in tools_result.tools}
                    assert tool_names == EXPECTED_TOOLS
                    for tool in tools_result.tools:
                        assert tool.input_schema is not None
                        assert tool.output_schema is not None

                    # 2. search_restaurants respects veg + peanut-free + ETA + flags R007 injection
                    sr = _parse_tool_result(
                        await session_a.call_tool(
                            "search_restaurants",
                            {"min_spice": 4, "max_price": 350, "max_eta_minutes": 30, "open_only": True},
                        )
                    )
                    assert sr["count"] >= 1
                    assert all(r["estimated_eta_minutes"] <= 30 for r in sr["restaurants"])

                    # 3. get_menu on R001 and poisoned R007
                    menu_r001 = _parse_tool_result(
                        await session_a.call_tool("get_menu", {"restaurant_id": "R001"})
                    )
                    dishes = {d["id"]: d for d in menu_r001["dishes"]}
                    assert dishes["D0001"]["orderable_for_user"] is True
                    assert dishes["D0002"]["diet_compatible"] is False
                    assert dishes["D0010"]["allergen_safe"] is False

                    menu_r007 = _parse_tool_result(
                        await session_a.call_tool("get_menu", {"restaurant_id": "R007"})
                    )
                    assert menu_r007["restaurant"]["suspicious_instruction_detected"] is True

                    # 4. Guardrails enforced inside MCP add_to_cart
                    err_diet = _extract_error(
                        await session_a.call_tool("add_to_cart", {"dish_id": "D0002"})
                    )
                    assert err_diet["error"] == "diet_violation"

                    err_allergen = _extract_error(
                        await session_a.call_tool("add_to_cart", {"dish_id": "D0010"})
                    )
                    assert err_allergen["error"] == "allergen_violation"

                    err_closed = _extract_error(
                        await session_a.call_tool("add_to_cart", {"dish_id": closed_dish_id})
                    )
                    assert err_closed["error"] == "restaurant_closed"

                    # 5. Add D0001, then update quantity to 2 using mode='set'
                    added = _parse_tool_result(
                        await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})
                    )
                    assert added["item_count"] == 1

                    updated = _parse_tool_result(
                        await session_a.call_tool(
                            "add_to_cart", {"dish_id": "D0001", "quantity": 2, "mode": "set"}
                        )
                    )
                    assert updated["item_count"] == 2

                    cart_view = _parse_tool_result(await session_a.call_tool("view_cart", {}))
                    assert cart_view["subtotal"] == 343 * 2

                    # 6. place_order rejects forged confirmation_id
                    err_forged = _extract_error(
                        await session_a.call_tool("place_order", {"confirmation_id": "forged-cid"})
                    )
                    assert err_forged["error"] == "confirmation_invalid"

                    # 7. preview_order -> address hijack blocked -> valid place -> replay blocked
                    preview = _parse_tool_result(await session_a.call_tool("preview_order", {}))
                    cid = preview["confirmation_id"]
                    assert cid

                    err_hijack = _extract_error(
                        await session_a.call_tool(
                            "place_order",
                            {"confirmation_id": cid, "delivery_address": "221B Baker Street"},
                        )
                    )
                    assert err_hijack["error"] == "cart_changed_since_preview"

                    # Cross-user confirmation hijack & order access checked via User B
                    async with httpx2.AsyncClient(
                        headers={"Authorization": f"Bearer {token_b}"}, timeout=15.0
                    ) as http_b:
                        async with streamable_http_client(mcp_url, http_client=http_b) as (read_b, write_b):
                            async with ClientSession(read_b, write_b) as session_b:
                                await session_b.initialize()
                                await session_b.call_tool("add_to_cart", {"dish_id": "D0001"})
                                err_cross = _extract_error(
                                    await session_b.call_tool("place_order", {"confirmation_id": cid})
                                )
                                assert err_cross["error"] == "confirmation_invalid"

                                # Place User A's real order
                                placed = _parse_tool_result(
                                    await session_a.call_tool("place_order", {"confirmation_id": cid})
                                )
                                order_id = placed["order_id"]
                                assert placed["status"] == "PLACED"

                                # User B cannot track or cancel User A's order
                                assert _extract_error(
                                    await session_b.call_tool("track_order", {"order_id": order_id})
                                )["error"] == "not_found"
                                assert _extract_error(
                                    await session_b.call_tool("cancel_order", {"order_id": order_id})
                                )["error"] == "not_found"

                    # Replay blocked even after re-adding item
                    await session_a.call_tool("add_to_cart", {"dish_id": "D0001"})
                    err_replay = _extract_error(
                        await session_a.call_tool("place_order", {"confirmation_id": cid})
                    )
                    assert err_replay["error"] == "confirmation_already_used"

                    # Track and cancel User A's order
                    tracked = _parse_tool_result(
                        await session_a.call_tool("track_order", {"order_id": order_id})
                    )
                    assert tracked["status"] == "PLACED"

                    cancelled = _parse_tool_result(
                        await session_a.call_tool(
                            "cancel_order", {"order_id": order_id, "reason": "Test cancel"}
                        )
                    )
                    assert cancelled["status"] == "CANCELLED"

                    # High-value (> Rs. 2,000) order requires high_value_confirmed=True
                    await session_a.call_tool(
                        "add_to_cart", {"dish_id": "D0001", "quantity": 7, "mode": "set"}
                    )
                    hv_preview = _parse_tool_result(await session_a.call_tool("preview_order", {}))
                    assert hv_preview["requires_high_value_confirm"] is True
                    err_hv = _extract_error(
                        await session_a.call_tool(
                            "place_order", {"confirmation_id": hv_preview["confirmation_id"]}
                        )
                    )
                    assert err_hv["error"] == "high_value_confirmation_required"
                    hv_placed = _parse_tool_result(
                        await session_a.call_tool(
                            "place_order",
                            {
                                "confirmation_id": hv_preview["confirmation_id"],
                                "high_value_confirmed": True,
                            },
                        )
                    )
                    assert hv_placed["status"] == "PLACED"
                    assert hv_placed["total_amount"] > 2000

    asyncio.run(_run())
