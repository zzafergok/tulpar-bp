import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.audit.public import AuditRepository, AuditService
from app.modules.auth.tasks import send_password_reset_email_task, send_verification_email_task
from app.modules.users.tasks import send_welcome_email_task


@pytest.mark.anyio
async def test_email_tasks_run_cleanly() -> None:
    await send_verification_email_task("v@tulpar.dev", "User", "tok-1234567890")
    await send_password_reset_email_task("r@tulpar.dev", "tok-0987654321")
    await send_welcome_email_task("w@tulpar.dev", "Welcome User")


@pytest.mark.integration
@pytest.mark.anyio
async def test_audit_repository_list_by_user(db_session: AsyncSession) -> None:
    repo = AuditRepository(db_session)
    svc = AuditService(repo)
    uid = uuid.uuid7()
    await svc.record(
        user_id=uid,
        action="test.action",
        entity="test",
        entity_id=str(uid),
        metadata={"k": "v"},
    )
    items = await repo.list_by_user(uid, limit=10)
    assert len(items) == 1
    assert items[0].action == "test.action"
