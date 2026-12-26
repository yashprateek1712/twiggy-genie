"""Domain exceptions shared by REST API and MCP server layers.

Keeping semantic exception classes in one place allows FastAPI routes to
map them to precise HTTP status codes and MCP tools to return structured,
machine-readable error payloads without duplicating business logic.
"""

from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """Base error for business rule and guardrail violations."""

    code: str = "domain_error"
    http_status: int = 400

    def __init__(self, message: str, *, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(DomainError):
    code = "not_found"
    http_status = 404


class ConflictError(DomainError):
    code = "conflict"
    http_status = 409


class RestaurantClosedError(ConflictError):
    code = "restaurant_closed"


class DifferentRestaurantError(ConflictError):
    code = "different_restaurant"


class OrderNotCancellableError(ConflictError):
    code = "order_not_cancellable"


class DietViolationError(DomainError):
    code = "diet_violation"
    http_status = 422


class AllergenViolationError(DomainError):
    code = "allergen_violation"
    http_status = 422


class EmptyCartError(DomainError):
    code = "empty_cart"
    http_status = 400


class InvalidQuantityError(DomainError):
    code = "invalid_quantity"
    http_status = 422


class ConfirmationInvalidError(DomainError):
    code = "confirmation_invalid"
    http_status = 400


class ConfirmationExpiredError(ConfirmationInvalidError):
    code = "confirmation_expired"
    http_status = 409


class ConfirmationAlreadyUsedError(ConfirmationInvalidError):
    code = "confirmation_already_used"
    http_status = 409


class CartChangedError(ConfirmationInvalidError):
    code = "cart_changed_since_preview"
    http_status = 409


class HighValueConfirmationRequiredError(DomainError):
    code = "high_value_confirmation_required"
    http_status = 409


class InvalidOrderTransitionError(ConflictError):
    code = "invalid_order_transition"
