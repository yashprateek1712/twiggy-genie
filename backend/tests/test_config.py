from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import DEPLOYED_FRONTEND_ORIGIN, Settings


def test_production_rejects_development_jwt_secret() -> None:
    with pytest.raises(ValidationError, match="Production requires a unique JWT_SECRET_KEY"):
        Settings(
            ENVIRONMENT="production",
            JWT_SECRET_KEY="dev-only-insecure-secret-change-in-production-32chars",
        )


def test_production_accepts_strong_jwt_secret() -> None:
    settings = Settings(ENVIRONMENT="production", JWT_SECRET_KEY="x" * 48)
    assert settings.ENVIRONMENT == "production"


def test_groq_model_is_configurable_for_production() -> None:
    settings = Settings(LLM_PROVIDER="groq", LLM_MODEL="openai/gpt-oss-20b")
    assert settings.resolved_llm_model == "openai/gpt-oss-20b"


def test_deployed_vercel_origin_is_always_in_cors_allowlist() -> None:
    settings = Settings(CORS_ORIGINS="http://localhost:3000")
    assert DEPLOYED_FRONTEND_ORIGIN in settings.cors_origins_list
