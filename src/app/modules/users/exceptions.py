from app.core.errors import ConflictError, NotFoundError


class UserNotFound(NotFoundError):
    """Raised when target user does not exist or has been soft-deleted."""

    code = "USER_NOT_FOUND"
    message = "User not found"


class EmailTaken(ConflictError):
    """Raised on duplicate user email registration or creation."""

    code = "EMAIL_TAKEN"
    message = "Email already in use"
