from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.session import get_session
from app.core.db.uow import UnitOfWork
from app.core.security.deps import HasherDep
from app.modules.audit.public import AuditRepository, AuditService
from app.modules.users.repository import UserRepository
from app.modules.users.service import UserService


def get_user_service(
    session: Annotated[AsyncSession, Depends(get_session)],
    hasher: HasherDep,
) -> UserService:
    """Assemble UserService wired with request-scoped session, UoW, and AuditService."""
    return UserService(
        repo=UserRepository(session),
        uow=UnitOfWork(session),
        hasher=hasher,
        audit=AuditService(AuditRepository(session)),
    )


UserServiceDep = Annotated[UserService, Depends(get_user_service)]
