from typing import Any

from pydantic import BaseModel


class PageMeta(BaseModel):
    """Cursor pagination metadata."""

    next_cursor: str | None = None
    has_more: bool = False


class Envelope[T](BaseModel):
    """Standard success JSON response envelope."""

    success: bool = True
    data: T
    meta: PageMeta | None = None


class OkFlag(BaseModel):
    """Boolean confirmation payload."""

    ok: bool = True


class ErrorDetail(BaseModel):
    """Structured error payload inside ErrorEnvelope."""

    code: str
    message: str
    details: Any = None


class ErrorEnvelope(BaseModel):
    """Standard failure JSON response envelope."""

    success: bool = False
    error: ErrorDetail
    requestId: str | None = None
