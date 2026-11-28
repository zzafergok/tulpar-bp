from collections.abc import Callable
from typing import Annotated, cast

import structlog
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import ForbiddenError, UnauthorizedError
from app.core.security.jwt import AccessClaims, TokenManager
from app.core.security.password import PasswordHasher
from app.core.security.rbac import Permission, Role, has_permission

_bearer_scheme = HTTPBearer(auto_error=False)


def get_token_manager(request: Request) -> TokenManager:
    """Resolve TokenManager singleton stored in app.state."""
    return cast(TokenManager, request.app.state.token_manager)


def get_password_hasher(request: Request) -> PasswordHasher:
    """Resolve PasswordHasher singleton stored in app.state."""
    return cast(PasswordHasher, request.app.state.password_hasher)


async def get_current_claims(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
    token_manager: Annotated[TokenManager, Depends(get_token_manager)],
) -> AccessClaims:
    """Authenticate Bearer JWT and bind user_id to structlog contextvars."""
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing bearer token", code="UNAUTHORIZED")
    claims = token_manager.verify_access_token(credentials.credentials)
    structlog.contextvars.bind_contextvars(user_id=str(claims.user_id))
    return claims


TokenManagerDep = Annotated[TokenManager, Depends(get_token_manager)]
HasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]
CurrentClaims = Annotated[AccessClaims, Depends(get_current_claims)]


def require_permission(permission: Permission) -> Callable[[CurrentClaims], AccessClaims]:
    """Build FastAPI dependency enforcing RBAC permission for the authenticated role."""

    def _checker(claims: CurrentClaims) -> AccessClaims:
        try:
            role = Role(claims.role)
        except ValueError as exc:
            raise ForbiddenError("Insufficient permissions", code="FORBIDDEN") from exc
        if not has_permission(role, permission):
            raise ForbiddenError("Insufficient permissions", code="FORBIDDEN")
        return claims

    return _checker
