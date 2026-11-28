from app.core.errors import BadRequestError, UnauthorizedError


class InvalidCredentialsError(UnauthorizedError):
    """Raised when login credentials do not match."""

    code = "INVALID_CREDENTIALS"
    message = "Invalid email or password"


class InvalidRefreshTokenError(UnauthorizedError):
    """Raised when refresh token does not exist or has expired."""

    code = "INVALID_REFRESH_TOKEN"
    message = "Refresh token is invalid or expired"


class RefreshTokenReusedError(UnauthorizedError):
    """Raised when an already-rotated refresh token is presented again."""

    code = "REFRESH_TOKEN_REUSED"
    message = "Refresh token reuse detected; session family revoked"


class InvalidActionTokenError(BadRequestError):
    """Raised when email verification or password reset token is invalid."""

    code = "INVALID_ACTION_TOKEN"
    message = "Token is invalid or expired"
