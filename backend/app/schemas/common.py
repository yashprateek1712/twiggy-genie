"""Shared API response schemas."""

from __future__ import annotations

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Health check response payload."""

    status: str
    service: str
    version: str
    database: str


class ErrorResponse(BaseModel):
    """Consistent structured error envelope."""

    error: str
    detail: str
