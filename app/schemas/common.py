"""Shared response envelope (Section 20) and pagination contracts."""

from __future__ import annotations

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

DataT = TypeVar("DataT")


class SuccessResponse(BaseModel, Generic[DataT]):
    """The one success shape used by every endpoint."""

    success: bool = True
    data: DataT | None = None
    message: str | None = None


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict | None = None


class ErrorResponse(BaseModel):
    """Documented for OpenAPI; produced by the centralized exception handlers."""

    success: bool = False
    data: None = None
    error: ErrorDetail


def ok(data: object = None, message: str | None = None) -> dict:
    """Build the success envelope. Routes return this directly."""
    return {"success": True, "data": data, "message": message}


class PageParams(BaseModel):
    model_config = ConfigDict(extra="forbid")

    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class PagedResult(BaseModel, Generic[DataT]):
    items: list[DataT]
    total: int
    limit: int
    offset: int


ERROR_RESPONSES: dict[int | str, dict] = {
    400: {"model": ErrorResponse, "description": "Business rule violation"},
    401: {"model": ErrorResponse, "description": "Not authenticated"},
    403: {"model": ErrorResponse, "description": "Not authorized"},
    404: {"model": ErrorResponse, "description": "Not found"},
    409: {"model": ErrorResponse, "description": "Conflict"},
    422: {"model": ErrorResponse, "description": "Validation error"},
    429: {"model": ErrorResponse, "description": "Rate limited"},
}
