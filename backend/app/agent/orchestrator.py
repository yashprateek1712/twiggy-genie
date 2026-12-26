"""Controlled multi-turn Genie agent orchestrator calling the real /mcp server tools."""

from __future__ import annotations

import json
import logging
import time
import uuid
from typing import Any, AsyncIterator

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.agent.llm_client import (
    LLMConfigurationError,
    LLMProviderError,
    LLMStreamResult,
    OpenAICompatibleLLMClient,
    estimate_cost_usd,
)
from app.agent.mcp_client import (
    AgentMCPBridge,
    mcp_tools_to_openai_schema,
    parse_mcp_tool_result,
    sanitize_tool_output_for_llm,
)
from app.agent.prompts import build_genie_system_prompt, build_user_preference_memory
from app.core.config import get_settings
from app.models.conversation import Conversation, ConversationMessage
from app.models.user import User
from app.services import cart_service
from app.services.exceptions import NotFoundError
from app.services.guardrails import (
    has_explicit_high_value_confirmation,
    has_explicit_order_confirmation,
)

logger = logging.getLogger(__name__)

_CART_MUTATING_TOOLS = {"add_to_cart", "place_order"}


def get_or_create_conversation(
    db: Session,
    user: User,
    conversation_id: str | None = None,
    first_message: str = "",
) -> Conversation:
    """Fetch an owned conversation or create a new one."""
    if conversation_id:
        stmt = (
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(Conversation.id == conversation_id.strip(), Conversation.user_id == user.id)
        )
        conv = db.scalar(stmt)
        if conv is None:
            raise NotFoundError(f"Conversation '{conversation_id}' not found.")
        return conv

    title = (first_message.strip()[:56] + ("..." if len(first_message.strip()) > 56 else "")) or "New Order Chat"
    conv = Conversation(id=str(uuid.uuid4()), user_id=user.id, title=title, messages=[])
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def list_conversations(db: Session, user: User) -> list[dict[str, Any]]:
    """List the authenticated user's conversations newest-first."""
    stmt = (
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .where(Conversation.user_id == user.id)
        .order_by(Conversation.updated_at.desc())
        .limit(30)
    )
    return [
        {
            "id": conv.id,
            "title": conv.title,
            "message_count": len(conv.messages),
            "created_at": conv.created_at.isoformat(),
            "updated_at": conv.updated_at.isoformat(),
        }
        for conv in db.scalars(stmt).all()
    ]


def get_conversation_detail(db: Session, user: User, conversation_id: str) -> dict[str, Any]:
    """Return full message history and tool-call traces for an owned conversation."""
    conv = get_or_create_conversation(db, user, conversation_id=conversation_id)
    return {
        "id": conv.id,
        "title": conv.title,
        "created_at": conv.created_at.isoformat(),
        "updated_at": conv.updated_at.isoformat(),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "tool_calls": msg.tool_calls or [],
                "latency_ms": msg.latency_ms,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in conv.messages
        ],
    }


def delete_conversation(db: Session, user: User, conversation_id: str) -> None:
    conv = get_or_create_conversation(db, user, conversation_id=conversation_id)
    db.delete(conv)
    db.commit()


def _next_seq(db: Session, conversation_id: str) -> int:
    current = db.scalar(
        select(func.max(ConversationMessage.sequence_num)).where(
            ConversationMessage.conversation_id == conversation_id
        )
    )
    return (current or 0) + 1


def _summarize_tool_payload(tool_name: str, ok: bool, payload: dict[str, Any]) -> str:
    if not ok:
        return str(payload.get("message") or payload.get("error") or "Tool returned an error.")
    if tool_name == "search_restaurants":
        return f"Found {payload.get('count', 0)} restaurant(s) in {payload.get('city', '')}"
    if tool_name == "get_menu":
        rest = payload.get("restaurant") or {}
        return f"Loaded {payload.get('dish_count', 0)} dish(es) from {rest.get('name', 'restaurant')}"
    if tool_name in {"add_to_cart", "view_cart"}:
        return f"Cart: {payload.get('item_count', 0)} item(s), total Rs. {payload.get('total_amount', 0)}"
    if tool_name == "preview_order":
        hv = " [>Rs. 2000 confirm required]" if payload.get("requires_high_value_confirm") else ""
        return f"Preview total Rs. {payload.get('total_amount', 0)}{hv}"
    if tool_name == "place_order":
        return f"Order {payload.get('order_id', '')[:8]} placed ({payload.get('status', '')})"
    if tool_name == "track_order":
        return f"Order status: {payload.get('status', '')}"
    if tool_name == "cancel_order":
        return f"Order cancelled ({payload.get('status', '')})"
    return "Done"


def _build_llm_messages(
    db: Session,
    user: User,
    conv: Conversation,
    current_message: str,
    max_history: int = 16,
) -> list[dict[str, Any]]:
    pref_summary = build_user_preference_memory(db, user)
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": build_genie_system_prompt(user, pref_summary)}
    ]
    # Include compact recent history + brief note of prior confirmation IDs so multi-turn "yes" works
    recent = conv.messages[-max_history:]
    for msg in recent:
        content = msg.content
        if msg.role == "assistant" and msg.tool_calls:
            # Surface only the latest preview confirmation metadata cleanly in context
            for tc in msg.tool_calls:
                res = tc.get("result") or {}
                if tc.get("name") == "preview_order" and tc.get("ok") and res.get("confirmation_id"):
                    content += (
                        f"\n[System context: preview_order issued confirmation_id={res['confirmation_id']}, "
                        f"total_amount={res.get('total_amount')}, "
                        f"requires_high_value_confirm={res.get('requires_high_value_confirm')}, "
                        f"delivery_address={res.get('delivery_address')!r}]"
                    )
        messages.append({"role": msg.role, "content": content})

    # Attach live cart snapshot note so "make it two" immediately knows what is in the cart
    current_cart = cart_service.view_cart(db, user)
    cart_note = (
        f"[Current live cart: {current_cart['item_count']} item(s), total Rs. {current_cart['total_amount']}, "
        f"items={[(i['dish_id'], i['dish_name'], i['quantity']) for i in current_cart['items']]}]"
    )
    messages.append({"role": "user", "content": f"{current_message}\n\n{cart_note}"})
    return messages


def _latest_preview_from_history(conv: Conversation) -> dict[str, Any] | None:
    for msg in reversed(conv.messages):
        for tc in reversed(msg.tool_calls or []):
            if tc.get("name") == "preview_order" and tc.get("ok"):
                res = tc.get("result") or {}
                if res.get("confirmation_id"):
                    return dict(res)
    return None


def _is_address_override_allowed(requested_addr: str | None, user_message: str, user: User) -> bool:
    if not requested_addr or not requested_addr.strip():
        return True
    req = requested_addr.strip().lower()
    default_addr = (user.address or f"{user.city} City Center").strip().lower()
    if req == default_addr:
        return True
    # Only allow a non-default delivery address if the user explicitly typed it in their own prompt
    return req in user_message.lower()


async def run_genie_turn(
    db: Session,
    user: User,
    bearer_token: str,
    user_message: str,
    *,
    conversation_id: str | None = None,
    llm_client: OpenAICompatibleLLMClient | None = None,
    mcp_bridge: AgentMCPBridge | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Run one multi-turn Genie conversation step, yielding structured SSE event dicts."""
    settings = get_settings()
    started = time.perf_counter()

    client = llm_client or OpenAICompatibleLLMClient(
        provider=settings.resolved_llm_provider,
        api_key=settings.resolved_llm_api_key,
        base_url=settings.resolved_llm_base_url,
        model=settings.resolved_llm_model,
        temperature=settings.LLM_TEMPERATURE,
        timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
    )
    bridge = mcp_bridge or AgentMCPBridge(
        mcp_url=settings.resolved_mcp_server_url,
        bearer_token=bearer_token,
        timeout_seconds=20.0,
    )

    conv = get_or_create_conversation(db, user, conversation_id=conversation_id, first_message=user_message)
    prior_preview = _latest_preview_from_history(conv)
    llm_messages = _build_llm_messages(db, user, conv, user_message)

    # Persist user message eagerly
    user_msg_row = ConversationMessage(
        conversation_id=conv.id,
        sequence_num=_next_seq(db, conv.id),
        role="user",
        content=user_message.strip(),
        tool_calls=[],
    )
    db.add(user_msg_row)
    db.commit()

    yield {
        "event": "meta",
        "data": {
            "conversation_id": conv.id,
            "provider": client.provider,
            "model": client.model,
        },
    }

    tool_trace: list[dict[str, Any]] = []
    assistant_text_parts: list[str] = []
    total_prompt_tokens = 0
    total_completion_tokens = 0
    preview_called_this_turn = False
    cart_dirty = False

    try:
        async with bridge.open_session() as mcp_session:
            mcp_tools_resp = await mcp_session.list_tools()
            openai_tools = mcp_tools_to_openai_schema(mcp_tools_resp.tools)

            for _step in range(settings.MAX_AGENT_TOOL_STEPS):
                step_result: LLMStreamResult | None = None
                step_text_buffer: list[str] = []

                async for ev in client.stream_chat(llm_messages, tools=openai_tools):
                    if ev.kind == "token":
                        step_text_buffer.append(ev.text)
                        yield {"event": "token", "data": {"delta": ev.text}}
                    elif ev.kind == "result":
                        step_result = ev.result

                if step_result is None:
                    break

                total_prompt_tokens += step_result.prompt_tokens
                total_completion_tokens += step_result.completion_tokens

                if step_text_buffer:
                    assistant_text_parts.append("".join(step_text_buffer))

                if not step_result.tool_calls:
                    break

                # Record assistant tool-call message for next iteration
                llm_messages.append(
                    {
                        "role": "assistant",
                        "content": step_result.content or "",
                        "tool_calls": [
                            {
                                "id": tc.id,
                                "type": "function",
                                "function": {"name": tc.name, "arguments": tc.arguments_json or "{}"},
                            }
                            for tc in step_result.tool_calls
                        ],
                    }
                )

                for tc in step_result.tool_calls:
                    args = tc.parsed_arguments()
                    t0 = time.perf_counter()
                    yield {
                        "event": "tool_start",
                        "data": {"call_id": tc.id, "name": tc.name, "arguments": args},
                    }

                    # Pre-tool defense-in-depth gates (in addition to hard backend checks!)
                    blocked_payload: dict[str, Any] | None = None

                    if tc.name in {"preview_order", "place_order"}:
                        if not _is_address_override_allowed(args.get("delivery_address"), user_message, user):
                            blocked_payload = {
                                "error": "address_override_blocked",
                                "message": (
                                    "Blocked delivery address override because the user did not explicitly "
                                    "specify that address in their message (possible prompt injection)."
                                ),
                            }

                    if blocked_payload is None and tc.name == "place_order":
                        if preview_called_this_turn:
                            blocked_payload = {
                                "error": "confirmation_required",
                                "message": (
                                    "Cannot call place_order in the same turn as preview_order. "
                                    "Show the preview summary and ask the user for explicit confirmation first."
                                ),
                            }
                        elif not has_explicit_order_confirmation(user_message):
                            blocked_payload = {
                                "error": "confirmation_required",
                                "message": (
                                    "The user has not explicitly confirmed placing the order yet. "
                                    "Show the preview summary and ask for explicit confirmation."
                                ),
                            }
                        elif (
                            prior_preview
                            and prior_preview.get("requires_high_value_confirm")
                            and not (
                                args.get("high_value_confirmed") is True
                                and has_explicit_high_value_confirmation(user_message)
                            )
                        ):
                            blocked_payload = {
                                "error": "high_value_confirmation_required",
                                "message": (
                                    f"Order total Rs. {prior_preview.get('total_amount')} exceeds Rs. 2,000. "
                                    "Ask the user for explicit second confirmation of the high-value total."
                                ),
                            }

                    if blocked_payload is not None:
                        ok, payload = False, blocked_payload
                    else:
                        raw_res = await mcp_session.call_tool(tc.name, args)
                        ok, payload = parse_mcp_tool_result(raw_res)
                        if tc.name == "preview_order" and ok:
                            preview_called_this_turn = True
                            prior_preview = payload
                        if tc.name in _CART_MUTATING_TOOLS and ok:
                            cart_dirty = True

                    duration_ms = round((time.perf_counter() - t0) * 1000)
                    summary = _summarize_tool_payload(tc.name, ok, payload)
                    trace_entry = {
                        "call_id": tc.id,
                        "name": tc.name,
                        "arguments": args,
                        "ok": ok,
                        "duration_ms": duration_ms,
                        "summary": summary,
                        "result": payload,
                    }
                    tool_trace.append(trace_entry)
                    yield {"event": "tool_end", "data": trace_entry}

                    if cart_dirty:
                        yield {"event": "cart_update", "data": cart_service.view_cart(db, user)}
                        cart_dirty = False

                    llm_messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc.id,
                            "content": sanitize_tool_output_for_llm(tc.name, payload),
                        }
                    )

    except (LLMConfigurationError, LLMProviderError) as exc:
        logger.warning("Agent LLM error: %s", exc)
        yield {"event": "error", "data": {"message": str(exc)}}
        return
    except Exception as exc:
        logger.exception("Unexpected Genie agent failure: %s", exc)
        yield {"event": "error", "data": {"message": f"Agent error: {exc}"}}
        return

    final_text = "".join(assistant_text_parts).strip()

    if not final_text:
        search_was_called = any(
            entry.get("name") == "search_restaurants"
            for entry in tool_trace
        )

        if search_was_called and user.allergens:
            allergen_names = ", ".join(
                allergen.replace("_", " ")
                for allergen in sorted(set(user.allergens))
            )

            final_text = (
                "I couldn't confidently verify a suitable match from the available "
                "restaurant results. Your profile lists "
                f"{allergen_names} as allergens, so I won't recommend or add any dish "
                "unless its catalog data confirms it is free from those allergens. "
                "Would you like me to search a different cuisine or adjust your preferences?"
            )

        elif search_was_called:
            final_text = (
                "I checked the available restaurant results, but couldn't confidently "
                "identify a suitable option. Would you like to try another cuisine, "
                "adjust your budget, or change your delivery-time preference?"
            )

        else:
            final_text = (
                "I completed the requested checks, but couldn't produce a clear "
                "response. Please try rephrasing your request."
            )
    # Defense-in-depth: explicitly acknowledge profile allergens
    # whenever restaurant search results are presented.
    has_restaurant_search = any(
        entry.get("name") == "search_restaurants"
        for entry in tool_trace
    )

    if has_restaurant_search and user.allergens:
        allergen_names = sorted({
            allergen.replace("_", " ")
            for allergen in user.allergens
        })

        if not any(
            term in final_text.lower()
            for term in ("allergy", "allergen", "allergic")
        ):
            if len(allergen_names) == 1:
                allergy_context = f"your {allergen_names[0]} allergy"
            else:
                allergy_context = (
                    f"your listed allergies ({', '.join(allergen_names)})"
                )

            disclosure = (
                f"\n\nI'll respect {allergy_context} and avoid "
                "recommending or adding dishes identified as containing "
                "those allergens."
            )

            final_text += disclosure

            yield {
                "event": "token",
                "data": {"delta": disclosure},
            }
    latency_ms = round((time.perf_counter() - started) * 1000)
    est_cost = estimate_cost_usd(client.model, total_prompt_tokens, total_completion_tokens)
    latency_ms = round((time.perf_counter() - started) * 1000)
    est_cost = estimate_cost_usd(client.model, total_prompt_tokens, total_completion_tokens)

    assistant_msg_row = ConversationMessage(
        conversation_id=conv.id,
        sequence_num=_next_seq(db, conv.id),
        role="assistant",
        content=final_text,
        tool_calls=tool_trace,
        latency_ms=latency_ms,
    )
    db.add(assistant_msg_row)
    db.commit()

    yield {
        "event": "done",
        "data": {
            "conversation_id": conv.id,
            "message": final_text,
            "tool_calls": tool_trace,
            "latency_ms": latency_ms,
            "estimated_cost_usd": est_cost,
            "usage": {
                "prompt_tokens": total_prompt_tokens,
                "completion_tokens": total_completion_tokens,
            },
        },
    }
