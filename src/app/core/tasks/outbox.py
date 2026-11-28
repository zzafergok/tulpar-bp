import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

import structlog
from sqlalchemy import JSON, DateTime, String, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db.base import Base
from app.core.db.mixins import TimestampMixin, UUIDPkMixin

logger = structlog.get_logger(__name__)


class OutboxEvent(UUIDPkMixin, TimestampMixin, Base):
    """Transactional outbox table guaranteeing DB state + background job consistency."""

    __tablename__ = "outbox_events"

    event_type: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False, default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


async def enqueue_outbox_event(
    session: AsyncSession,
    event_type: str,
    payload: dict[str, object],
) -> OutboxEvent:
    """Append an outbox event into the caller's active transaction (flushed, not committed)."""
    event = OutboxEvent(
        id=uuid.uuid7(),
        event_type=event_type,
        payload=payload,
    )
    session.add(event)
    await session.flush()
    return event


OutboxDispatcher = Callable[[str, dict[str, object]], Awaitable[None]]


async def dispatch_pending_outbox(
    session_factory: async_sessionmaker[AsyncSession],
    dispatcher: OutboxDispatcher,
    batch_size: int = 50,
) -> int:
    """Publish unprocessed outbox events via dispatcher and stamp processed_at."""
    dispatched = 0
    async with session_factory() as session:
        stmt = (
            select(OutboxEvent)
            .where(OutboxEvent.processed_at.is_(None))
            .order_by(OutboxEvent.created_at.asc())
            .limit(batch_size)
        )
        events = list((await session.scalars(stmt)).all())
        for event in events:
            try:
                await dispatcher(event.event_type, event.payload)
                event.processed_at = datetime.now(UTC)
                dispatched += 1
            except Exception as exc:
                logger.warning(
                    "outbox_dispatch_failed",
                    event_id=str(event.id),
                    event_type=event.event_type,
                    error=str(exc),
                )
        await session.commit()
    return dispatched
