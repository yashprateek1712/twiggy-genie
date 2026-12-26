"""Pydantic request schemas for Commerce API (restaurants, cart, and orders)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class AddToCartRequest(BaseModel):
    dish_id: str = Field(min_length=2, max_length=16)
    quantity: int = Field(default=1, ge=0, le=50)
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=50)


class PreviewOrderRequest(BaseModel):
    delivery_address: str | None = Field(default=None, max_length=500)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(min_length=1, max_length=100)
    high_value_confirmed: bool = False
    delivery_address: str | None = Field(default=None, max_length=500)


class CancelOrderRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
