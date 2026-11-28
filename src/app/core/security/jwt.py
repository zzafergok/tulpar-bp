import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import JWTSettings
from app.core.errors import UnauthorizedError

PURPOSE_VERIFY_EMAIL = "verify_email"
PURPOSE_RESET_PASSWORD = "reset_password"  # noqa: S105 - action token purpose label, not a credential


@dataclass(frozen=True, slots=True)
class AccessClaims:
    """Decoded claims extracted from a verified access JWT."""

    user_id: uuid.UUID
    session_id: uuid.UUID
    role: str


class TokenManager:
    """JWT access and single-purpose action token issuer/verifier."""

    def __init__(self, settings: JWTSettings) -> None:
        self._access_secret = settings.access_secret.get_secret_value()
        self._refresh_secret = settings.refresh_secret.get_secret_value()
        self._access_ttl = timedelta(seconds=settings.access_ttl_seconds)
        self._refresh_ttl = timedelta(seconds=settings.refresh_ttl_seconds)
        self._issuer = settings.issuer

    @property
    def access_ttl_seconds(self) -> int:
        return int(self._access_ttl.total_seconds())

    @property
    def refresh_ttl(self) -> timedelta:
        return self._refresh_ttl

    @property
    def refresh_pepper(self) -> str:
        return self._refresh_secret

    def sign_access_token(self, user_id: uuid.UUID, session_id: uuid.UUID, role: str) -> str:
        """Issue signed HS256 JWT access token."""
        now = datetime.now(UTC)
        payload = {
            "iss": self._issuer,
            "sub": str(user_id),
            "sid": str(session_id),
            "role": role,
            "jti": str(uuid.uuid7()),
            "iat": now,
            "exp": now + self._access_ttl,
        }
        return jwt.encode(payload, self._access_secret, algorithm="HS256")

    def verify_access_token(self, token: str) -> AccessClaims:
        """Validate signature, issuer, and expiry of an access JWT."""
        try:
            decoded = jwt.decode(
                token,
                self._access_secret,
                algorithms=["HS256"],
                issuer=self._issuer,
                options={"require": ["iss", "sub", "sid", "role", "exp"]},
            )
            return AccessClaims(
                user_id=uuid.UUID(str(decoded["sub"])),
                session_id=uuid.UUID(str(decoded["sid"])),
                role=str(decoded["role"]),
            )
        except Exception as exc:
            raise UnauthorizedError(
                "Invalid or expired access token",
                code="INVALID_TOKEN",
            ) from exc

    def sign_action_token(
        self,
        user_id: uuid.UUID,
        purpose: str,
        ttl: timedelta,
    ) -> str:
        """Issue short-lived signed token for verify-email or reset-password."""
        now = datetime.now(UTC)
        payload = {
            "iss": self._issuer,
            "sub": str(user_id),
            "purpose": purpose,
            "jti": str(uuid.uuid7()),
            "iat": now,
            "exp": now + ttl,
        }
        return jwt.encode(payload, self._refresh_secret, algorithm="HS256")

    def verify_action_token(self, token: str, expected_purpose: str) -> uuid.UUID:
        """Validate action token purpose, signature, and expiry."""
        try:
            decoded = jwt.decode(
                token,
                self._refresh_secret,
                algorithms=["HS256"],
                issuer=self._issuer,
                options={"require": ["iss", "sub", "purpose", "exp"]},
            )
            if str(decoded["purpose"]) != expected_purpose:
                raise UnauthorizedError("Invalid action token purpose", code="INVALID_ACTION_TOKEN")
            return uuid.UUID(str(decoded["sub"]))
        except UnauthorizedError:
            raise
        except Exception as exc:
            raise UnauthorizedError(
                "Invalid or expired token",
                code="INVALID_ACTION_TOKEN",
            ) from exc
