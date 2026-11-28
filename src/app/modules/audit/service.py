import uuid

from app.modules.audit.models import AuditLog
from app.modules.audit.repository import AuditRepository


class AuditService:
    """Domain service recording audit trail events within active transactions."""

    def __init__(self, repo: AuditRepository) -> None:
        self._repo = repo

    async def record(
        self,
        *,
        user_id: uuid.UUID | None,
        action: str,
        entity: str,
        entity_id: str,
        metadata: dict[str, object] | None = None,
    ) -> AuditLog:
        """Record an audit log row (flushed inside caller's transaction)."""
        entry = AuditLog(
            id=uuid.uuid7(),
            user_id=user_id,
            action=action,
            entity=entity,
            entity_id=entity_id,
            metadata_json=metadata or {},
        )
        return await self._repo.add(entry)
