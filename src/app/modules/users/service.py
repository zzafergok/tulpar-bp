import uuid
from collections.abc import Sequence

from app.core.db.uow import UnitOfWork
from app.core.security.password import PasswordHasher
from app.core.security.rbac import Role
from app.core.tasks.outbox import enqueue_outbox_event
from app.modules.audit.public import AuditService
from app.modules.users.events import USER_CREATED_EVENT
from app.modules.users.exceptions import EmailTaken, UserNotFound
from app.modules.users.models import User
from app.modules.users.repository import UserRepository
from app.modules.users.schemas import UserCreate, UserListParams, UserUpdate


class UserService:
    """Framework-agnostic business service for user profiles and administration."""

    def __init__(
        self,
        repo: UserRepository,
        uow: UnitOfWork,
        hasher: PasswordHasher,
        audit: AuditService | None = None,
    ) -> None:
        self._repo = repo
        self._uow = uow
        self._hasher = hasher
        self._audit = audit

    async def get(self, user_id: uuid.UUID) -> User:
        """Fetch active user by ID or raise UserNotFound."""
        user = await self._repo.get_by_id(user_id)
        if user is None:
            raise UserNotFound(details={"id": str(user_id)})
        return user

    async def list(self, params: UserListParams) -> tuple[Sequence[User], bool]:
        """Return slice of users up to params.limit plus has_more indicator."""
        rows = list(await self._repo.list(params))
        has_more = len(rows) > params.limit
        if has_more:
            rows = rows[: params.limit]
        return rows, has_more

    async def create(self, data: UserCreate, *, actor_id: uuid.UUID | None = None) -> User:
        """Create a user, enqueue welcome outbox event, audit, and commit explicitly."""
        email = data.email.lower()
        if await self._repo.get_by_email(email):
            raise EmailTaken

        user = User(
            id=uuid.uuid7(),
            email=email,
            password_hash=await self._hasher.hash(data.password.get_secret_value()),
            display_name=data.display_name,
            role=str(data.role),
        )
        await self._repo.add(user)
        await enqueue_outbox_event(
            self._uow.session,
            USER_CREATED_EVENT,
            {"email": user.email, "display_name": user.display_name},
        )
        if self._audit is not None:
            await self._audit.record(
                user_id=actor_id,
                action="users.created",
                entity="user",
                entity_id=str(user.id),
                metadata={"role": str(data.role)},
            )
        await self._uow.commit()
        return user

    async def update_profile(self, user_id: uuid.UUID, data: UserUpdate) -> User:
        """Update authenticated user's profile fields."""
        user = await self.get(user_id)
        user.display_name = data.display_name
        if self._audit is not None:
            await self._audit.record(
                user_id=user.id,
                action="users.profile_updated",
                entity="user",
                entity_id=str(user.id),
            )
        await self._uow.commit()
        await self._uow.refresh(user)
        return user

    async def soft_delete(self, target_id: uuid.UUID, *, actor_id: uuid.UUID) -> None:
        """Soft-delete user account without erasing audit trail."""
        user = await self.get(target_id)
        await self._repo.soft_delete(user)
        if self._audit is not None:
            await self._audit.record(
                user_id=actor_id,
                action="users.deleted",
                entity="user",
                entity_id=str(target_id),
                metadata={"role": Role.ADMIN},
            )
        await self._uow.commit()
