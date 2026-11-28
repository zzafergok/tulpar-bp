import base64
import uuid

from pydantic import BaseModel, Field

from app.core.errors import BadRequestError


def encode_cursor(item_id: uuid.UUID) -> str:
    """Encode a UUID keyset cursor as URL-safe base64 without padding."""
    return base64.urlsafe_b64encode(item_id.bytes).decode("ascii").rstrip("=")


def decode_cursor(cursor: str) -> uuid.UUID:
    """Decode a URL-safe base64 cursor string back into UUID."""
    if not cursor:
        raise BadRequestError("Cursor cannot be empty", code="INVALID_CURSOR")
    padding = "=" * (-len(cursor) % 4)
    try:
        raw = base64.urlsafe_b64decode(cursor + padding)
        return uuid.UUID(bytes=raw)
    except Exception as exc:
        raise BadRequestError("Invalid pagination cursor", code="INVALID_CURSOR") from exc


class CursorParams(BaseModel):
    """Validated query parameters for keyset pagination."""

    cursor: str | None = None
    limit: int = Field(default=20, ge=1, le=100)
