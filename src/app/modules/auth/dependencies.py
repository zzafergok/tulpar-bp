from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.session import get_session
from app.core.db.uow import UnitOfWork
from app.core.security.deps import HasherDep, TokenManagerDep
from app.modules.audit.public import AuditRepository, AuditService
from app.modules.auth.repository import SessionRepository
from app.modules.auth.service import AuthService
from app.modules.users.public import UserRepository


def get_auth_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    hasher: HasherDep,
    tokens: TokenManagerDep,
) -> AuthService:
    """Assemble AuthService wired with request-scoped repositories, UoW, and AuditService."""
    return AuthService(
        users=UserRepository(session),
        sessions=SessionRepository(session),
        uow=UnitOfWork(session),
        hasher=hasher,
        tokens=tokens,
        audit=AuditService(AuditRepository(session)),
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]
