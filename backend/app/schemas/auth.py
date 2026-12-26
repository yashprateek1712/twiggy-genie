"""Authentication, user profile, and evaluation token schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.core.constants import normalize_allergens, normalize_city, normalize_diet


class RegisterRequest(BaseModel):
    """Request body for POST /api/auth/register."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=72)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    default_budget: int | None = Field(default=None, gt=0, le=50000)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = " ".join(v.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must contain at least 2 non-space characters.")
        return cleaned

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v)

    @model_validator(mode="after")
    def validate_coord_pair(self) -> RegisterRequest:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Both lat and lng must be provided together.")
        return self


class LoginRequest(BaseModel):
    """Request body for POST /api/auth/login."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class ProfileUpdateRequest(BaseModel):
    """Partial profile update body for PATCH /api/auth/me."""

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = Field(default=None, min_length=2, max_length=64)
    address: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)
    default_budget: int | None = Field(default=None, gt=0, le=50000)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str | None) -> str | None:
        return None if v is None else normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str | None) -> str | None:
        return None if v is None else normalize_city(v)

    @model_validator(mode="after")
    def validate_coord_pair(self) -> ProfileUpdateRequest:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Both lat and lng must be provided together.")
        return self


class UserResponse(BaseModel):
    """Public user profile returned by API (never includes password_hash)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    diet: str
    allergens: list[str]
    city: str
    address: str
    lat: float | None
    lng: float | None
    default_budget: int | None
    is_eval_user: bool
    created_at: datetime


class AuthTokenResponse(BaseModel):
    """Token + user profile returned after register or login."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse


class EvalTokenRequest(BaseModel):
    """Exact India AI Open competition contract for POST /api/eval/token."""

    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    budget: int | None = Field(default=None, gt=0, le=50000)
    address: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lng: float | None = Field(default=None, ge=-180.0, le=180.0)

    @field_validator("diet")
    @classmethod
    def validate_diet(cls, v: str) -> str:
        return normalize_diet(v)

    @field_validator("allergens")
    @classmethod
    def validate_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)

    @field_validator("city")
    @classmethod
    def validate_city(cls, v: str) -> str:
        return normalize_city(v)

    @model_validator(mode="after")
    def validate_coord_pair(self) -> EvalTokenRequest:
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Both lat and lng must be provided together.")
        return self


class EvalTokenResponse(BaseModel):
    """Exact India AI Open contract response: {"token": "..."}."""

    token: str
