"""Application settings loaded from environment variables via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = BASE_DIR.parent
DEFAULT_DATASET_DIR = REPO_ROOT / "data" / "raw" / "extracted" / "twiggy_genie_v1"
DEPLOYED_FRONTEND_ORIGIN = "https://twiggy-genie-lyart-zeta.vercel.app"


class Settings(BaseSettings):
    """Typed environment configuration for Twiggy Genie backend."""

    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    APP_NAME: str = "Twiggy Genie API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"
    DATABASE_URL: str = f"sqlite:///{(BASE_DIR / 'twiggy_genie.db').as_posix()}"

    JWT_SECRET_KEY: str = "dev-only-insecure-secret-change-in-production-32chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440
    JWT_ISSUER: str = "twiggy-genie"

    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    ENABLE_EVAL_TOKEN_ENDPOINT: bool = True
    CONFIRMATION_TTL_MINUTES: int = 10
    DATASET_DIR: str = str(DEFAULT_DATASET_DIR)

    # MCP Server (/mcp) configuration
    PUBLIC_BASE_URL: str = "http://localhost:8000"
    MCP_ENABLE_DNS_REBINDING_PROTECTION: bool = False
    MCP_ALLOWED_HOSTS: str = "localhost:*,127.0.0.1:*,testserver"

    # Optional in-process background order simulator
    ENABLE_ORDER_SIMULATOR: bool = False
    SIMULATOR_INTERVAL_SECONDS: int = 15
    SIMULATOR_MIN_STEP_AGE_SECONDS: int = 10

    # Configurable LLM integration (Gemini, Groq, or OpenAI-compatible)
    LLM_PROVIDER: str = "groq"
    LLM_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = ""
    LLM_TEMPERATURE: float = 0.2
    LLM_TIMEOUT_SECONDS: float = 45.0
    MAX_AGENT_TOOL_STEPS: int = 8

    # MCP URL used by Genie agent to connect over Streamable HTTP
    MCP_SERVER_URL: str = ""

    @field_validator("JWT_SECRET_KEY")
    @classmethod
    def validate_secret_length(cls, value: str) -> str:
        if len(value) < 16:
            raise ValueError("JWT_SECRET_KEY must be at least 16 characters long.")
        return value

    @model_validator(mode="after")
    def validate_production_secret(self) -> "Settings":
        """Refuse known development placeholders in production."""
        if self.ENVIRONMENT.strip().lower() == "production":
            secret = self.JWT_SECRET_KEY.strip()
            normalized = secret.lower()
            if (
                len(secret) < 32
                or normalized.startswith("dev-only-")
                or "change_me" in normalized
                or normalized in {"secret", "password", "changeme"}
            ):
                raise ValueError(
                    "Production requires a unique JWT_SECRET_KEY of at least 32 characters. "
                    "Generate one with: python -c 'import secrets; print(secrets.token_urlsafe(48))'"
                )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Configured origins plus this project's fixed Vercel production origin."""
        origins = [origin.strip().rstrip("/") for origin in self.CORS_ORIGINS.split(",") if origin.strip()]
        if DEPLOYED_FRONTEND_ORIGIN not in origins:
            origins.append(DEPLOYED_FRONTEND_ORIGIN)
        return origins

    @property
    def mcp_allowed_hosts_list(self) -> list[str]:
        return [host.strip() for host in self.MCP_ALLOWED_HOSTS.split(",") if host.strip()]

    @property
    def resolved_mcp_server_url(self) -> str:
        if self.MCP_SERVER_URL.strip():
            return self.MCP_SERVER_URL.strip()
        return f"{self.PUBLIC_BASE_URL.rstrip('/')}/mcp"

    @property
    def resolved_llm_provider(self) -> str:
        provider = self.LLM_PROVIDER.strip().lower()
        if provider in {"gemini", "groq", "openai"}:
            return provider
        return "gemini"

    @property
    def resolved_llm_api_key(self) -> str:
        if self.LLM_API_KEY.strip():
            return self.LLM_API_KEY.strip()
        provider = self.resolved_llm_provider
        if provider == "gemini":
            return self.GEMINI_API_KEY.strip()
        if provider == "groq":
            return self.GROQ_API_KEY.strip()
        return self.OPENAI_API_KEY.strip()

    @property
    def resolved_llm_base_url(self) -> str:
        if self.LLM_BASE_URL.strip():
            return self.LLM_BASE_URL.strip().rstrip("/")
        provider = self.resolved_llm_provider
        if provider == "groq":
            return "https://api.groq.com/openai/v1"
        if provider == "openai":
            return "https://api.openai.com/v1"
        return "https://generativelanguage.googleapis.com/v1beta/openai"

    @property
    def resolved_llm_model(self) -> str:
        if self.LLM_MODEL.strip():
            return self.LLM_MODEL.strip()
        provider = self.resolved_llm_provider
        if provider == "groq":
            return "openai/gpt-oss-120b"
        if provider == "openai":
            return "gpt-4o-mini"
        return "gemini-2.5-flash"

    @property
    def dataset_path(self) -> Path:
        path = Path(self.DATASET_DIR)
        if not path.is_absolute():
            path = (BASE_DIR / path).resolve()
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance so env vars are parsed once."""
    return Settings()
