import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.core.db.uow import UnitOfWork
from app.core.security.jwt import (
    PURPOSE_RESET_PASSWORD,
    PURPOSE_VERIFY_EMAIL,
    TokenManager,
)
from app.core.security.password import PasswordHasher
from app.core.security.rbac import Role
from app.core.security.tokens import generate_opaque_token, hash_token, verify_token_hash
from app.core.tasks.outbox import enqueue_outbox_event
from app.modules.audit.public import AuditService
from app.modules.auth.exceptions import (
    InvalidActionTokenError,
    InvalidCredentialsError,
    InvalidRefreshTokenError,
    RefreshTokenReusedError,
)
from app.modules.auth.models import Session
from app.modules.auth.repository import SessionRepository
from app.modules.auth.schemas import LoginRequest, RegisterRequest
from app.modules.users.public import EmailTaken, User, UserRepository


@dataclass(frozen=True, slots=True)
class AuthIssueResult:
    """Service result carrying authenticated User entity and issued token pair."""

    user: User
    access_token: str
    refresh_token: str
    expires_in_seconds: int


class AuthService:
    """Framework-agnostic authentication service with rotation, reuse detection, and outbox."""

    def __init__(
        self,
        users: UserRepository,
        sessions: SessionRepository,
        uow: UnitOfWork,
        hasher: PasswordHasher,
        tokens: TokenManager,
        audit: AuditService | None = None,
    ) -> None:
        self._users = users
        self._sessions = sessions
        self._uow = uow
        self._hasher = hasher
        self._tokens = tokens
        self._audit = audit

    async def register(
        self,
        data: RegisterRequest,
        *,
        user_agent: str | None = None,
    ) -> AuthIssueResult:
        """Create account, open initial session, enqueue verification outbox, and commit."""
        email = data.email.lower()
        if await self._users.get_by_email(email):
            raise EmailTaken

        user = User(
            id=uuid.uuid7(),
            email=email,
            password_hash=await self._hasher.hash(data.password.get_secret_value()),
            display_name=data.display_name,
            role=Role.USER,
        )
        await self._users.add(user)

        result = await self._issue_session(user, family_id=uuid.uuid7(), user_agent=user_agent)

        verify_token = self._tokens.sign_action_token(
            user.id, PURPOSE_VERIFY_EMAIL, timedelta(hours=24)
        )
        await enqueue_outbox_event(
            self._uow.session,
            "auth.send_verification_email",
            {
                "user_id": str(user.id),
                "email": user.email,
                "display_name": user.display_name,
                "token": verify_token,
            },
        )
        await self._audit_event(user.id, "auth.registered", "user", str(user.id))
        await self._uow.commit()
        return result

    async def login(self, data: LoginRequest, *, user_agent: str | None = None) -> AuthIssueResult:
        """Authenticate email/password, transparently rehash outdated passwords, issue session."""
        email = data.email.lower()
        raw_password = data.password.get_secret_value()
        user = await self._users.get_by_email(email)
        if user is None:
            await self._hasher.dummy_verify(raw_password)
            await self._audit_event(None, "auth.login_failed", "auth", email)
            await self._uow.commit()
            raise InvalidCredentialsError

        valid, updated_hash = await self._hasher.verify_and_update(raw_password, user.password_hash)
        if not valid:
            await self._audit_event(user.id, "auth.login_failed", "user", str(user.id))
            await self._uow.commit()
            raise InvalidCredentialsError

        if updated_hash is not None:
            user.password_hash = updated_hash

        result = await self._issue_session(user, family_id=uuid.uuid7(), user_agent=user_agent)
        await self._audit_event(user.id, "auth.logged_in", "user", str(user.id))
        await self._uow.commit()
        return result

    async def refresh(
        self,
        raw_refresh_token: str,
        *,
        user_agent: str | None = None,
    ) -> AuthIssueResult:
        """Rotate refresh token once; revoke entire token family on reuse."""
        digest = hash_token(raw_refresh_token, pepper=self._tokens.refresh_pepper)
        sess = await self._sessions.get_by_token_hash(digest)
        if sess is None or not verify_token_hash(
            sess.refresh_token_hash, raw_refresh_token, pepper=self._tokens.refresh_pepper
        ):
            raise InvalidRefreshTokenError

        if sess.revoked_at is not None:
            await self._sessions.revoke_family(sess.family_id)
            await self._audit_event(
                sess.user_id,
                "auth.refresh_token_reused",
                "session",
                str(sess.family_id),
            )
            await self._uow.commit()
            raise RefreshTokenReusedError

        if sess.expires_at <= datetime.now(UTC):
            raise InvalidRefreshTokenError

        user = await self._users.get_by_id(sess.user_id)
        if user is None:
            raise InvalidRefreshTokenError

        await self._sessions.revoke_by_id(sess.id)
        result = await self._issue_session(user, family_id=sess.family_id, user_agent=user_agent)
        await self._audit_event(user.id, "auth.token_refreshed", "session", str(sess.family_id))
        await self._uow.commit()
        return result

    async def logout(self, raw_refresh_token: str) -> None:
        """Revoke the session matching raw_refresh_token idempotently."""
        digest = hash_token(raw_refresh_token, pepper=self._tokens.refresh_pepper)
        sess = await self._sessions.get_by_token_hash(digest)
        if sess is None:
            return
        await self._sessions.revoke_by_id(sess.id)
        await self._audit_event(sess.user_id, "auth.logged_out", "session", str(sess.id))
        await self._uow.commit()

    async def logout_all(self, user_id: uuid.UUID) -> None:
        """Revoke every active refresh session belonging to user_id."""
        await self._sessions.revoke_all_for_user(user_id)
        await self._audit_event(user_id, "auth.logged_out_all", "user", str(user_id))
        await self._uow.commit()

    async def verify_email(self, raw_token: str) -> None:
        """Verify email action token and activate verified flag on user."""
        try:
            user_id = self._tokens.verify_action_token(raw_token, PURPOSE_VERIFY_EMAIL)
        except Exception as exc:
            raise InvalidActionTokenError from exc

        user = await self._users.get_by_id(user_id)
        if user is None:
            raise InvalidActionTokenError
        user.email_verified = True
        await self._audit_event(user.id, "auth.email_verified", "user", str(user.id))
        await self._uow.commit()

    async def forgot_password(self, email: str) -> None:
        """Enqueue password reset email via outbox silently regardless of user existence."""
        user = await self._users.get_by_email(email.lower())
        if user is None:
            return
        reset_token = self._tokens.sign_action_token(
            user.id, PURPOSE_RESET_PASSWORD, timedelta(hours=1)
        )
        await enqueue_outbox_event(
            self._uow.session,
            "auth.send_password_reset_email",
            {"user_id": str(user.id), "email": user.email, "token": reset_token},
        )
        await self._uow.commit()

    async def reset_password(self, raw_token: str, new_password: str) -> None:
        """Validate reset token, update Argon2id password hash, and revoke active sessions."""
        try:
            user_id = self._tokens.verify_action_token(raw_token, PURPOSE_RESET_PASSWORD)
        except Exception as exc:
            raise InvalidActionTokenError from exc

        user = await self._users.get_by_id(user_id)
        if user is None:
            raise InvalidActionTokenError

        user.password_hash = await self._hasher.hash(new_password)
        await self._sessions.revoke_all_for_user(user.id)
        await self._audit_event(user.id, "auth.password_reset", "user", str(user.id))
        await self._uow.commit()

    async def _issue_session(
        self,
        user: User,
        *,
        family_id: uuid.UUID,
        user_agent: str | None,
    ) -> AuthIssueResult:
        raw_refresh = generate_opaque_token(32)
        refresh_hash = hash_token(raw_refresh, pepper=self._tokens.refresh_pepper)
        sess = Session(
            id=uuid.uuid7(),
            user_id=user.id,
            family_id=family_id,
            refresh_token_hash=refresh_hash,
            user_agent=user_agent[:255] if user_agent else None,
            expires_at=datetime.now(UTC) + self._tokens.refresh_ttl,
        )
        await self._sessions.add(sess)
        access_token = self._tokens.sign_access_token(user.id, sess.id, user.role)
        return AuthIssueResult(
            user=user,
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in_seconds=self._tokens.access_ttl_seconds,
        )

    async def _audit_event(
        self,
        user_id: uuid.UUID | None,
        action: str,
        entity: str,
        entity_id: str,
    ) -> None:
        if self._audit is not None:
            await self._audit.record(
                user_id=user_id,
                action=action,
                entity=entity,
                entity_id=entity_id,
            )
