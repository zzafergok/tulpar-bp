import uuid
from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.models import AuditLog


class AuditRepository:
    """SQLAlchemy persistence repository for immutable audit logs."""

    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def add(self, entry: AuditLog) -> AuditLog:
        """Persist and flush an audit entry inside the current transaction."""
        self._s.add(entry)
        await self._s.flush()
        return entry

    async def list_by_user(self, user_id: uuid.UUID, limit: int = 20) -> Sequence[AuditLog]:
        """Return recent audit records associated with user_id."""
        stmt = (
            select(AuditLog)
            .where(AuditLog.user_id == user_id)
            .order_by(AuditLog.created_at.desc())
            .limit(min(max(limit, 1), 100))
        )
        return (await self._s.scalars(stmt)).all()
