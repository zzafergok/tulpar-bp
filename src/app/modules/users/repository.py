import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db.errors import is_unique_violation
from app.core.http.pagination import decode_cursor
from app.modules.users.exceptions import EmailTaken
from app.modules.users.models import User
from app.modules.users.schemas import UserListParams


class UserRepository:
    """Async SQLAlchemy repository for User persistence."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
        return await self._s.scalar(stmt)

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email.lower().strip(), User.deleted_at.is_(None))
        return await self._s.scalar(stmt)

    async def list(self, params: UserListParams) -> Sequence[User]:
        stmt = (
            select(User)
            .where(User.deleted_at.is_(None))
            .order_by(User.id.asc())
            .limit(params.limit + 1)
        )
        if params.role is not None:
            stmt = stmt.where(User.role == str(params.role))
        if params.cursor:
            stmt = stmt.where(User.id > decode_cursor(params.cursor))
        return (await self._s.scalars(stmt)).all()

    async def add(self, user: User) -> User:
        self._s.add(user)
        try:
            await self._s.flush()
        except IntegrityError as exc:
            if is_unique_violation(exc, constraint="uq_users_email") or is_unique_violation(exc):
                raise EmailTaken from exc
            raise
        return user

    async def soft_delete(self, user: User) -> None:
        user.deleted_at = datetime.now(UTC)
        await self._s.flush()
