import uuid
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import Session


class SessionRepository:
    """Async SQLAlchemy repository managing refresh sessions and token families."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def add(self, sess: Session) -> Session:
        """Persist and flush a new refresh session row."""
        self._s.add(sess)
        await self._s.flush()
        return sess

    async def get_by_token_hash(self, token_hash: str) -> Session | None:
        """Fetch refresh session matching SHA-256 digest."""
        stmt = select(Session).where(Session.refresh_token_hash == token_hash)
        return await self._s.scalar(stmt)

    async def revoke_by_id(self, session_id: uuid.UUID) -> None:
        """Mark a single refresh session revoked."""
        now = datetime.now(UTC)
        stmt = (
            update(Session)
            .where(Session.id == session_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self._s.execute(stmt)
        await self._s.flush()

    async def revoke_family(self, family_id: uuid.UUID) -> None:
        """Revoke every session belonging to a compromised token family."""
        now = datetime.now(UTC)
        stmt = (
            update(Session)
            .where(Session.family_id == family_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self._s.execute(stmt)
        await self._s.flush()

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        """Revoke all active refresh sessions for user_id."""
        now = datetime.now(UTC)
        stmt = (
            update(Session)
            .where(Session.user_id == user_id, Session.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        await self._s.execute(stmt)
        await self._s.flush()
