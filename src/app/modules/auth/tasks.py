from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.ext.asyncio.session import AsyncSession

from app.core.config import get_settings
from app.core.db.engine import create_engine
from app.core.mail import EmailMessage, build_mailer, render_template
from app.core.tasks.broker import broker
from app.core.tasks.outbox import dispatch_pending_outbox
from app.modules.auth.models import Session

logger = structlog.get_logger(__name__)


@broker.task
async def send_verification_email_task(email: str, display_name: str, token: str) -> None:
    """Idempotent task sending email verification token."""
    mailer = build_mailer(get_settings().smtp)
    html = render_template("verify_email.html", {"display_name": display_name, "token": token})
    await mailer.send(
        EmailMessage(
            to=email,
            subject="Verify your Tulpar email address",
            text_body=f"Verify your email with token: {token}",
            html_body=html,
        )
    )


@broker.task
async def send_password_reset_email_task(email: str, token: str) -> None:
    """Idempotent task sending password reset token."""
    mailer = build_mailer(get_settings().smtp)
    html = render_template("reset_password.html", {"token": token})
    await mailer.send(
        EmailMessage(
            to=email,
            subject="Reset your Tulpar password",
            text_body=f"Reset your password with token: {token}",
            html_body=html,
        )
    )


async def _dispatch_outbox_event(event_type: str, payload: dict[str, object]) -> None:
    if event_type == "auth.send_verification_email":
        await send_verification_email_task.kiq(
            str(payload["email"]),
            str(payload.get("display_name", "there")),
            str(payload["token"]),
        )
    elif event_type == "auth.send_password_reset_email":
        await send_password_reset_email_task.kiq(
            str(payload["email"]),
            str(payload["token"]),
        )
    elif event_type == "users.welcome_email":
        mailer = build_mailer(get_settings().smtp)
        display_name = str(payload.get("display_name", "there"))
        html = render_template("welcome.html", {"display_name": display_name})
        await mailer.send(
            EmailMessage(
                to=str(payload["email"]),
                subject="Welcome to Tulpar",
                text_body=f"Welcome to Tulpar, {display_name}!",
                html_body=html,
            )
        )


@broker.task(schedule=[{"cron": "* * * * *"}])
async def relay_outbox_task() -> int:
    """Publish pending transactional outbox rows to Taskiq worker queues."""
    settings = get_settings()
    engine = create_engine(settings.database)
    try:
        factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
            engine, expire_on_commit=False, autoflush=False
        )
        return await dispatch_pending_outbox(factory, _dispatch_outbox_event)
    finally:
        await engine.dispose()


@broker.task(schedule=[{"cron": "0 * * * *"}])
async def cleanup_expired_sessions_task() -> None:
    """Periodic job removing refresh sessions expired more than 7 days ago."""
    settings = get_settings()
    engine = create_engine(settings.database)
    try:
        cutoff = datetime.now(UTC) - timedelta(days=7)
        async with engine.begin() as conn:
            await conn.execute(delete(Session).where(Session.expires_at < cutoff))
        logger.info("expired_sessions_cleaned")
    finally:
        await engine.dispose()
