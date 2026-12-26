
"""Configurable OpenAI-compatible streaming LLM client (Gemini, Groq, OpenAI).

Supports streaming text, tool calls, usage tracking, and provider-aware
rate-limit retries.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import httpx2

logger = logging.getLogger(__name__)

# Approximate per-1M token pricing (USD) used for evaluation cost estimates.
_MODEL_PRICING_PER_1M: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.30, 2.50),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-1.5-flash": (0.075, 0.30),
    "openai/gpt-oss-120b": (0.33, 0.71),
    "openai/gpt-oss-20b": (0.075, 0.30),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "gpt-4o-mini": (0.15, 0.60),
}


def estimate_cost_usd(
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
) -> float:
    """Estimate API cost using reference per-token pricing."""
    in_rate, out_rate = _MODEL_PRICING_PER_1M.get(
        model.lower(), (0.30, 1.00)
    )
    cost = (
        (prompt_tokens / 1_000_000.0) * in_rate
        + (completion_tokens / 1_000_000.0) * out_rate
    )
    return round(cost, 6)


class LLMConfigurationError(Exception):
    """Raised when no LLM API key is configured."""


class LLMProviderError(Exception):
    """Raised when the upstream LLM provider returns an error."""


@dataclass
class LLMToolCall:
    id: str
    name: str
    arguments_json: str

    def parsed_arguments(self) -> dict[str, Any]:
        """Safely parse tool-call arguments."""
        if not self.arguments_json.strip():
            return {}

        try:
            data = json.loads(self.arguments_json)
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}


@dataclass
class LLMStreamResult:
    content: str = ""
    tool_calls: list[LLMToolCall] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    finish_reason: str | None = None


@dataclass
class LLMStreamEvent:
    kind: str  # "token" | "result"
    text: str = ""
    result: LLMStreamResult | None = None


def _parse_retry_delay(
    body: str,
    retry_after_header: str | None = None,
) -> float | None:
    """Extract a retry delay from provider headers or error messages.

    Supports examples such as:
      - try again in 6.5s
      - try again in 14m24s
      - try again in 1h14m24s
    """

    # Prefer the explicit delay in the error body when available.
    match = re.search(
        r"try again in\s+"
        r"(?:(\d+)h)?\s*"
        r"(?:(\d+)m)?\s*"
        r"([0-9.]+)s",
        body,
        re.IGNORECASE,
    )

    if match:
        hours = int(match.group(1) or 0)
        minutes = int(match.group(2) or 0)
        seconds = float(match.group(3))

        return hours * 3600 + minutes * 60 + seconds

    # Fall back to the numeric Retry-After header.
    if retry_after_header:
        try:
            return max(0.0, float(retry_after_header))
        except (TypeError, ValueError):
            pass

    return None


class OpenAICompatibleLLMClient:
    """Minimal asynchronous streaming chat-completions client."""

    def __init__(
        self,
        *,
        provider: str,
        api_key: str,
        base_url: str,
        model: str,
        temperature: float = 0.2,
        timeout_seconds: float = 45.0,
    ) -> None:
        self.provider = provider
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.timeout_seconds = timeout_seconds

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
    ) -> AsyncIterator[LLMStreamEvent]:
        """Stream a completion and return text, tool calls, and usage."""

        if not self.api_key:
            raise LLMConfigurationError(
                f"No API key configured for LLM_PROVIDER='{self.provider}'. "
                "Set GEMINI_API_KEY, GROQ_API_KEY, OPENAI_API_KEY, "
                "or LLM_API_KEY in .env."
            )

        url = f"{self.base_url}/chat/completions"

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "stream": True,
        }

        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"

        # Groq GPT-OSS requires explicit reasoning settings.
        if (
            self.provider == "groq"
            and self.model.lower().startswith("openai/gpt-oss")
        ):
            payload["reasoning_format"] = "hidden"
            payload["reasoning_effort"] = "low"

        if self.provider in {"openai", "groq"}:
            payload["stream_options"] = {"include_usage": True}

        content_parts: list[str] = []
        tc_buffers: dict[int, dict[str, str]] = {}

        prompt_tokens = 0
        completion_tokens = 0
        finish_reason: str | None = None

        # Four retries for ordinary rate limits.
        # Daily quota errors get only one retry after the provider's
        # stated reset interval, avoiding repeated useless requests.
        max_rate_limit_retries = 4

        async with httpx2.AsyncClient(
            timeout=self.timeout_seconds
        ) as client:

            for attempt in range(max_rate_limit_retries + 1):
                retry_wait: float | None = None

                async with client.stream(
                    "POST",
                    url,
                    headers=headers,
                    json=payload,
                ) as resp:

                    if resp.status_code == 429:
                        body = (
                            await resp.aread()
                        ).decode(
                            "utf-8",
                            errors="replace",
                        )[:2000]

                        body_lower = body.lower()

                        is_daily_limit = (
                            "(rpd)" in body_lower
                            or "requests per day" in body_lower
                        )

                        # Daily quota has a different reset window
                        # from the ordinary per-minute token limit.
                        retry_limit = (
                            1 if is_daily_limit
                            else max_rate_limit_retries
                        )

                        if attempt >= retry_limit:
                            logger.error(
                                "LLM rate-limit retries exhausted "
                                "provider=%s model=%s daily_limit=%s body=%s",
                                self.provider,
                                self.model,
                                is_daily_limit,
                                body,
                            )

                            raise LLMProviderError(
                                f"LLM provider '{self.provider}' "
                                f"returned HTTP 429 after {attempt} "
                                f"retry attempts: {body}"
                            )

                        retry_wait = _parse_retry_delay(
                            body,
                            resp.headers.get("retry-after"),
                        )

                        if retry_wait is None:
                            if is_daily_limit:
                                raise LLMProviderError(
                                    "The provider's daily request quota "
                                    "has been exhausted, but no reset "
                                    f"delay was supplied: {body}"
                                )

                            retry_wait = min(
                                2.0 ** attempt,
                                30.0,
                            )

                        # Avoid retrying before the provider's stated
                        # reset time. Cap extreme waits at one hour.
                        retry_wait = min(
                            max(retry_wait, 1.0),
                            3600.0,
                        ) + 0.5

                        logger.warning(
                            "LLM rate limited provider=%s model=%s "
                            "daily_limit=%s retry=%d wait=%.1fs",
                            self.provider,
                            self.model,
                            is_daily_limit,
                            attempt + 1,
                            retry_wait,
                        )

                    elif resp.status_code >= 400:
                        body = (
                            await resp.aread()
                        ).decode(
                            "utf-8",
                            errors="replace",
                        )[:1000]

                        logger.error(
                            "LLM provider error provider=%s "
                            "model=%s status=%d body=%s",
                            self.provider,
                            self.model,
                            resp.status_code,
                            body,
                        )

                        raise LLMProviderError(
                            f"LLM provider '{self.provider}' "
                            f"returned HTTP {resp.status_code}: {body}"
                        )

                    else:
                        # Consume the successful SSE stream.
                        async for raw_line in resp.aiter_lines():
                            line = raw_line.strip()

                            if not line or not line.startswith("data:"):
                                continue

                            data_str = line[5:].strip()

                            if data_str == "[DONE]":
                                break

                            try:
                                chunk = json.loads(data_str)
                            except json.JSONDecodeError:
                                continue

                            # Capture usage metadata.
                            usage = chunk.get("usage")

                            if isinstance(usage, dict):
                                prompt_tokens = int(
                                    usage.get("prompt_tokens")
                                    or prompt_tokens
                                )

                                completion_tokens = int(
                                    usage.get("completion_tokens")
                                    or completion_tokens
                                )

                            choices = chunk.get("choices") or []

                            if not choices:
                                continue

                            choice = choices[0]

                            if choice.get("finish_reason"):
                                finish_reason = str(
                                    choice["finish_reason"]
                                )

                            delta = choice.get("delta") or {}

                            # Stream regular assistant text.
                            text_delta = delta.get("content")

                            if isinstance(text_delta, str) and text_delta:
                                content_parts.append(text_delta)

                                yield LLMStreamEvent(
                                    kind="token",
                                    text=text_delta,
                                )

                            # Accumulate fragmented tool calls.
                            delta_tcs = delta.get("tool_calls") or []

                            for tc in delta_tcs:
                                idx = int(tc.get("index", 0))

                                buf = tc_buffers.setdefault(
                                    idx,
                                    {
                                        "id": "",
                                        "name": "",
                                        "arguments": "",
                                    },
                                )

                                if tc.get("id"):
                                    buf["id"] = str(tc["id"])

                                fn = tc.get("function") or {}

                                if fn.get("name"):
                                    buf["name"] += str(fn["name"])

                                if fn.get("arguments"):
                                    buf["arguments"] += str(
                                        fn["arguments"]
                                    )

                # The response context is now closed.
                # Sleep outside it so we do not hold the connection open.
                if retry_wait is not None:
                    await asyncio.sleep(retry_wait)
                    continue

                # Successful response: stop retrying.
                break

        tool_calls = [
            LLMToolCall(
                id=buf["id"] or f"call_{idx}",
                name=buf["name"],
                arguments_json=buf["arguments"],
            )
            for idx, buf in sorted(tc_buffers.items())
            if buf["name"]
        ]

        full_content = "".join(content_parts)

        # Estimate token counts when the provider omits usage metadata.
        if prompt_tokens == 0:
            prompt_tokens = max(
                1,
                len(json.dumps(messages)) // 4,
            )

        if completion_tokens == 0:
            tc_chars = sum(
                len(tc.name) + len(tc.arguments_json)
                for tc in tool_calls
            )

            completion_tokens = max(
                1,
                (len(full_content) + tc_chars) // 4,
            )

        yield LLMStreamEvent(
            kind="result",
            result=LLMStreamResult(
                content=full_content,
                tool_calls=tool_calls,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                finish_reason=finish_reason,
            ),
        )
