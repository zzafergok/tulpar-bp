from sqlalchemy.ext.asyncio import AsyncSession


class UnitOfWork:
    """Explicit transaction commit/rollback boundary controlled by service methods."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        """Return underlying AsyncSession shared across repositories in this unit."""
        return self._session

    async def commit(self) -> None:
        """Persist flushed changes within the active transaction."""
        await self._session.commit()

    async def refresh(self, instance: object) -> None:
        """Reload server-generated defaults (e.g. updated_at) on instance."""
        await self._session.refresh(instance)

    async def rollback(self) -> None:
        """Roll back pending changes."""
        await self._session.rollback()
