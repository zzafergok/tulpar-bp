import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.core.http.pagination import CursorParams
from app.core.security.rbac import Role


class UserCreate(BaseModel):
    """Validated payload for administrative user creation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=2, max_length=50)
    role: Role = Role.USER


class UserUpdate(BaseModel):
    """Validated payload for user self-profile updates."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    display_name: str = Field(min_length=2, max_length=50)


class UserRead(BaseModel):
    """Public user DTO projected safely from ORM User."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    display_name: str
    role: Role
    email_verified: bool
    created_at: datetime
    updated_at: datetime


class UserListParams(CursorParams):
    """Filter and cursor pagination query options for listing users."""

    role: Role | None = None
