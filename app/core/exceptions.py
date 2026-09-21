"""Application exceptions + centralized FastAPI handlers (Section 20 / 34).

Every error leaving the API has the same envelope. Stack traces never reach a
client.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class AppException(Exception):
    """Base for all deliberate application errors."""

    status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR
    error_code: str = "INTERNAL_ERROR"
    default_message: str = "An unexpected error occurred"

    def __init__(
        self,
        message: str | None = None,
        *,
        error_code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.message = message or self.default_message
        if error_code:
            self.error_code = error_code
        self.details = details or {}
        super().__init__(self.message)


class NotFoundException(AppException):
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "NOT_FOUND"
    default_message = "Resource was not found"


class UnauthorizedException(AppException):
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "UNAUTHORIZED"
    default_message = "Authentication is required"


class ForbiddenException(AppException):
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "FORBIDDEN"
    default_message = "You are not allowed to perform this action"


class ValidationException(AppException):
    status_code = status.HTTP_422_UNPROCESSABLE_ENTITY
    error_code = "VALIDATION_ERROR"
    default_message = "The request payload is invalid"


class ConflictException(AppException):
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"
    default_message = "The request conflicts with the current state"


class BusinessRuleException(AppException):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "BUSINESS_RULE_VIOLATION"
    default_message = "This operation violates a business rule"


class RateLimitException(AppException):
    status_code = status.HTTP_429_TOO_MANY_REQUESTS
    error_code = "RATE_LIMITED"
    default_message = "Too many requests. Please slow down."


# --- Domain-specific codes (Section 20 shows PRODUCT_NOT_FOUND style codes) ---


class ProductNotFoundException(NotFoundException):
    error_code = "PRODUCT_NOT_FOUND"
    default_message = "Product was not found"


class StoreNotFoundException(NotFoundException):
    error_code = "STORE_NOT_FOUND"
    default_message = "Store was not found"


class OrderNotFoundException(NotFoundException):
    error_code = "ORDER_NOT_FOUND"
    default_message = "Order was not found"


class DiscountNotFoundException(NotFoundException):
    error_code = "DISCOUNT_NOT_FOUND"
    default_message = "Discount was not found"


class SupplierNotFoundException(NotFoundException):
    error_code = "SUPPLIER_NOT_FOUND"
    default_message = "Supplier was not found"


class CategoryNotFoundException(NotFoundException):
    error_code = "CATEGORY_NOT_FOUND"
    default_message = "Category was not found"


class PurchaseOrderNotFoundException(NotFoundException):
    error_code = "PURCHASE_ORDER_NOT_FOUND"
    default_message = "Purchase order was not found"


class ExpenseNotFoundException(NotFoundException):
    error_code = "EXPENSE_NOT_FOUND"
    default_message = "Expense was not found"


class ProductOutOfStockException(ConflictException):
    error_code = "PRODUCT_OUT_OF_STOCK"
    default_message = "A product in this order is out of stock"


class ItemNotFoundException(NotFoundException):
    error_code = "ITEM_NOT_FOUND"
    default_message = "Item was not found"


class ItemOutOfStockException(ConflictException):
    error_code = "ITEM_OUT_OF_STOCK"
    default_message = "An item required by this batch is out of stock"


class BatchNotFoundException(NotFoundException):
    error_code = "BATCH_NOT_FOUND"
    default_message = "Batch was not found"


class ComboNotFoundException(NotFoundException):
    error_code = "COMBO_NOT_FOUND"
    default_message = "Combo was not found"


class ComboOutOfStockException(ConflictException):
    error_code = "COMBO_OUT_OF_STOCK"
    default_message = "A component of this combo is out of stock"


class SessionNotFoundException(NotFoundException):
    error_code = "CHAT_SESSION_NOT_FOUND"
    default_message = "Chat session was not found"


class SessionExpiredException(BusinessRuleException):
    error_code = "CHAT_SESSION_EXPIRED"
    default_message = "This chat session has expired. Please start a new one."


class StoreInactiveException(BusinessRuleException):
    error_code = "STORE_INACTIVE"
    default_message = "This store is not currently active"


class DiscountExhaustedException(ConflictException):
    error_code = "DISCOUNT_USAGE_EXHAUSTED"
    default_message = "This discount is no longer available"


class InvalidStateTransitionException(BusinessRuleException):
    error_code = "INVALID_STATE_TRANSITION"
    default_message = "That status change is not allowed"


class AIUnavailableException(AppException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    error_code = "AI_UNAVAILABLE"
    default_message = "The assistant is temporarily unavailable. Please try again shortly."


class NoOpenShiftException(BusinessRuleException):
    """V1.0.0.7 round 2: a cashier may not ring up a sale without an open
    shift (Enhance.txt item 3). 409, not 403 — this is a state problem
    ("open a shift first"), not a permission problem."""

    status_code = status.HTTP_409_CONFLICT
    error_code = "NO_OPEN_SHIFT"
    default_message = "Start a shift before creating an order"


class OrderNotVoidableException(BusinessRuleException):
    error_code = "ORDER_NOT_VOIDABLE"
    default_message = "This order can no longer be cancelled or voided"


class InvalidImageUploadException(ValidationException):
    """Product photo upload: wrong content-type or over the size cap."""

    error_code = "INVALID_IMAGE_UPLOAD"
    default_message = "That file can't be used as a product photo"


class SubscriptionRequiredException(ForbiddenException):
    """A free-tier store called a paid-plan-only endpoint (V1.0.0.4).

    403 rather than 402 so the client handles it with its existing
    permission-denied path; the distinct code lets the UI show an upgrade
    prompt when it wants to.
    """

    error_code = "SUBSCRIPTION_REQUIRED"
    default_message = "This feature is only available on a paid plan"


def _error_body(code: str, message: str, details: dict[str, Any] | None = None) -> dict:
    error: dict[str, Any] = {"code": code, "message": message}
    if details:
        error["details"] = details
    return {"success": False, "data": None, "error": error}


def register_exception_handlers(app: FastAPI) -> None:
    """Single place where errors become HTTP responses."""

    @app.exception_handler(AppException)
    async def _app_exception(request: Request, exc: AppException) -> JSONResponse:
        logger.warning(
            "application_error",
            extra={
                "error_code": exc.error_code,
                "path": request.url.path,
                "request_id": getattr(request.state, "request_id", None),
            },
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(exc.error_code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        fields = [
            {
                "field": ".".join(str(p) for p in err.get("loc", ())[1:]),
                "issue": err.get("msg", ""),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_error_body(
                "VALIDATION_ERROR", "The request payload is invalid", {"fields": fields}
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code_by_status = {
            400: "BAD_REQUEST",
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            409: "CONFLICT",
            413: "PAYLOAD_TOO_LARGE",
            429: "RATE_LIMITED",
        }
        code = code_by_status.get(exc.status_code, "HTTP_ERROR")
        detail = exc.detail if isinstance(exc.detail, str) else "Request failed"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(code, detail),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # Log fully server-side; expose nothing to the client (Section 20).
        logger.exception(
            "unhandled_exception",
            extra={
                "path": request.url.path,
                "request_id": getattr(request.state, "request_id", None),
            },
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body("INTERNAL_ERROR", "An unexpected error occurred"),
        )
