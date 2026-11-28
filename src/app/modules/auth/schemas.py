from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr

from app.modules.users.public import UserRead


class RegisterRequest(BaseModel):
    """Validated payload for user self-registration."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=2, max_length=50)


class LoginRequest(BaseModel):
    """Validated payload for email/password login."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr
    password: SecretStr = Field(min_length=8, max_length=128)


class RefreshRequest(BaseModel):
    """Validated payload for refresh token rotation."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    refresh_token: SecretStr = Field(min_length=16, max_length=512)


class LogoutRequest(BaseModel):
    """Validated payload for revoking a single refresh session."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    refresh_token: SecretStr = Field(min_length=16, max_length=512)


class VerifyEmailRequest(BaseModel):
    """Validated payload for verifying an account email address."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    token: SecretStr = Field(min_length=10, max_length=2048)


class ForgotPasswordRequest(BaseModel):
    """Validated payload for initiating password reset."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Validated payload for completing password reset."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    token: SecretStr = Field(min_length=10, max_length=2048)
    new_password: SecretStr = Field(min_length=8, max_length=128)


class AuthResponse(BaseModel):
    """Authenticated user profile paired with access JWT and opaque refresh token."""

    user: UserRead
    access_token: str
    refresh_token: str
    expires_in_seconds: int
