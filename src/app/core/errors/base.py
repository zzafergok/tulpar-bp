class AppError(Exception):
    """Base application error translated cleanly to HTTP ErrorEnvelope responses."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"
    message: str = "Unexpected error"

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        status_code: int | None = None,
        details: object = None,
    ) -> None:
        self.message = message or self.message
        self.code = code or self.code
        if status_code is not None:
            self.status_code = status_code
        self.details = details
        super().__init__(self.message)


class BadRequestError(AppError):
    """HTTP 400 error."""

    status_code = 400
    code = "BAD_REQUEST"
    message = "Bad request"


class UnauthorizedError(AppError):
    """HTTP 401 error."""

    status_code = 401
    code = "UNAUTHORIZED"
    message = "Unauthorized"


class ForbiddenError(AppError):
    """HTTP 403 error."""

    status_code = 403
    code = "FORBIDDEN"
    message = "Forbidden"


class NotFoundError(AppError):
    """HTTP 404 error."""

    status_code = 404
    code = "NOT_FOUND"
    message = "Resource not found"


class ConflictError(AppError):
    """HTTP 409 error."""

    status_code = 409
    code = "CONFLICT"
    message = "Conflict"


class ValidationAppError(AppError):
    """HTTP 422 domain validation error."""

    status_code = 422
    code = "VALIDATION_ERROR"
    message = "Validation error"
