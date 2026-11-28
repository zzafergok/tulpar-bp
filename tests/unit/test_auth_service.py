import uuid
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr

from app.core.config import JWTSettings
from app.core.security.jwt import TokenManager
from app.core.security.password import PasswordHasher
from app.modules.auth.exceptions import (
    InvalidActionTokenError,
    InvalidCredentialsError,
    RefreshTokenReusedError,
)
from app.modules.auth.models import Session
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.auth.service import AuthService
from app.modules.users.models import User


class FakeUserRepo:
    def __init__(self) -> None:
        self.by_id: dict[uuid.UUID, User] = {}

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.by_id.get(user_id)

    async def get_by_email(self, email: str) -> User | None:
        for u in self.by_id.values():
            if u.email == email.lower():
                return u
        return None

    async def add(self, user: User) -> User:
        now = datetime.now(UTC)
        user.created_at = now
        user.updated_at = now
        self.by_id[user.id] = user
        return user


class FakeSessionRepo:
    def __init__(self) -> None:
        self.by_id: dict[uuid.UUID, Session] = {}

    async def add(self, sess: Session) -> Session:
        self.by_id[sess.id] = sess
        return sess

    async def get_by_token_hash(self, token_hash: str) -> Session | None:
        for s in self.by_id.values():
            if s.refresh_token_hash == token_hash:
                return s
        return None

    async def revoke_by_id(self, session_id: uuid.UUID) -> None:
        if session_id in self.by_id:
            self.by_id[session_id].revoked_at = datetime.now(UTC)

    async def revoke_family(self, family_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        for s in self.by_id.values():
            if s.family_id == family_id and s.revoked_at is None:
                s.revoked_at = now

    async def revoke_all_for_user(self, user_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        for s in self.by_id.values():
            if s.user_id == user_id and s.revoked_at is None:
                s.revoked_at = now


class SpyHasher(PasswordHasher):
    def __init__(self) -> None:
        super().__init__()
        self.dummy_calls = 0

    async def dummy_verify(self, password: str) -> None:
        self.dummy_calls += 1
        await super().dummy_verify(password)


class FakeMemSession:
    def __init__(self) -> None:
        self.added: list[object] = []

    def add(self, obj: object) -> None:
        self.added.append(obj)

    async def flush(self) -> None:
        pass


class FakeUoW:
    def __init__(self) -> None:
        self.session = FakeMemSession()
        self.commits = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        pass


@pytest.mark.anyio
async def test_auth_service_register_login_refresh_and_reuse_detection() -> None:
    users = FakeUserRepo()
    sessions = FakeSessionRepo()
    uow = FakeUoW()
    hasher = SpyHasher()
    tokens = TokenManager(
        JWTSettings(
            access_secret=SecretStr("unit-access-secret-minimum-32-characters!!"),
            refresh_secret=SecretStr("unit-refresh-secret-minimum-32-characters!"),
        )
    )
    svc = AuthService(users, sessions, uow, hasher, tokens)  # type: ignore[arg-type]

    reg = await svc.register(
        RegisterRequest(
            email="Auth@Tulpar.dev",
            password=SecretStr("Password123!"),
            display_name="Auth",
        )
    )
    assert reg.user.email == "auth@tulpar.dev"
    assert len(uow.session.added) == 1  # verification outbox row flushed

    # Unknown email invokes dummy_verify
    with pytest.raises(InvalidCredentialsError):
        await svc.login(
            LoginRequest(email="unknown@tulpar.dev", password=SecretStr("Password123!"))
        )
    assert hasher.dummy_calls == 1

    # Rotate refresh token
    rotated = await svc.refresh(reg.refresh_token)
    assert rotated.refresh_token != reg.refresh_token

    # Reuse old refresh token triggers RefreshTokenReusedError and revokes family
    with pytest.raises(RefreshTokenReusedError):
        await svc.refresh(reg.refresh_token)
    with pytest.raises(RefreshTokenReusedError):
        await svc.refresh(rotated.refresh_token)

    with pytest.raises(InvalidActionTokenError):
        await svc.verify_email("not-a-valid-token")

    # Unknown forgot_password silently returns
    await svc.forgot_password("nobody@tulpar.dev")
