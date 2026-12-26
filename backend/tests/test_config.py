from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_rejects_development_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="Production requires a unique JWT_SECRET_KEY"):
        Settings(ENVIRONMENT="production", JWT_SECRET_KEY="dev-only-insecure-secret-change-in-production-32chars")


def test_production_accepts_strong_jwt_secret() -> None:
    settings = Settings(ENVIRONMENT="production", JWT_SECRET_KEY="x" * 48)
    assert settings.ENVIRONMENT == "production"


def test_groq_default_model_supports_tool_use() -> None:
    settings = Settings(LLM_PROVIDER="groq")
    assert settings.resolved_llm_model == "openai/gpt-oss-120b"
