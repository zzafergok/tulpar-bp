import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from app.core.security.rbac import Role
from app.modules.users.exceptions import EmailTaken, UserNotFound
from app.modules.users.models import User
from app.modules.users.schemas import UserCreate, UserListParams, UserUpdate
from app.modules.users.service import UserService


class FakeUserRepo:
    def __init__(self) -> None:
        self.users: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        u = self.users.get(user_id)
        if u is None or u.deleted_at is not None:
            return None
        return u

    async def get_by_email(self, email: str) -> User | None:
        for u in self.users.values():
            if u.email == email.lower() and u.deleted_at is None:
                return u
        return None

    async def list(self, params: UserListParams) -> Sequence[User]:
        items = [u for u in self.users.values() if u.deleted_at is None]
        if params.role is not None:
            items = [u for u in items if u.role == str(params.role)]
        return items[: params.limit + 1]

    async def add(self, user: User) -> User:
        now = datetime.now(UTC)
        user.created_at = now
        user.updated_at = now
        self.users[user.id] = user
        return user

    async def soft_delete(self, user: User) -> None:
        user.deleted_at = datetime.now(UTC)


class FakeHasher:
    async def hash(self, password: str) -> str:
        return f"hashed:{password}"


class FakeAudit:
    def __init__(self) -> None:
        self.actions: list[str] = []

    async def record(
        self,
        *,
        user_id: uuid.UUID | None,
        action: str,
        entity: str,
        entity_id: str,
        metadata: dict[str, object] | None = None,
    ) -> None:
        _ = (user_id, entity, entity_id, metadata)
        self.actions.append(action)


class FakeUoW:
    def __init__(self) -> None:
        self.commits = 0
        self.session = FakeSession()

    async def commit(self) -> None:
        self.commits += 1

    async def refresh(self, _instance: object) -> None:
        pass

    async def rollback(self) -> None:
        pass


class FakeSession:
    def add(self, _obj: object) -> None:
        pass

    async def flush(self) -> None:
        pass


@pytest.mark.anyio
async def test_users_service_crud_and_errors() -> None:
    repo = FakeUserRepo()
    uow = FakeUoW()
    audit = FakeAudit()
    svc = UserService(repo, uow, FakeHasher(), audit)  # type: ignore[arg-type]

    created = await svc.create(
        UserCreate(
            email="Member@Tulpar.dev",
            password=SecretStr("Password123!"),
            display_name="Member",
        ),
        actor_id=uuid.uuid7(),
    )
    assert created.email == "member@tulpar.dev"
    assert uow.commits == 1
    assert "users.created" in audit.actions

    with pytest.raises(EmailTaken):
        await svc.create(
            UserCreate(
                email="member@tulpar.dev",
                password=SecretStr("Password123!"),
                display_name="Dup",
            )
        )

    updated = await svc.update_profile(created.id, UserUpdate(display_name="Updated Name"))
    assert updated.display_name == "Updated Name"

    items, has_more = await svc.list(UserListParams(role=Role.USER, limit=10))
    assert len(items) == 1
    assert has_more is False

    await svc.soft_delete(created.id, actor_id=uuid.uuid7())
    with pytest.raises(UserNotFound):
        await svc.get(created.id)
