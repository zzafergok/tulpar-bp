from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.session import get_session
from app.core.security.deps import (
    CurrentClaims,
    HasherDep,
    TokenManagerDep,
    get_current_claims,
    require_permission,
)

SessionDep = Annotated[AsyncSession, Depends(get_session)]
CurrentUser = CurrentClaims

__all__ = [
    "CurrentUser",
    "HasherDep",
    "SessionDep",
    "TokenManagerDep",
    "get_current_claims",
    "require_permission",
]
