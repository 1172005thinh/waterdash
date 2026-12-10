from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class ErrorDetail(BaseModel):
    field: str
    message: str
    type: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class PageMeta(BaseModel):
    total: int
    page: int
    per_page: int


class HealthOut(BaseModel):
    status: Literal["ok"]
    database: Literal["ok"]


# Shared OpenAPI documentation for error responses.
ERROR_RESPONSES: dict[int | str, dict] = {
    404: {"model": ErrorResponse, "description": "Resource not found"},
    422: {"model": ErrorResponse, "description": "Invalid request parameters"},
    503: {"model": ErrorResponse, "description": "Database not loaded"},
}
