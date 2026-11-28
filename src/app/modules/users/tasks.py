import structlog

from app.core.config import get_settings
from app.core.mail import EmailMessage, build_mailer, render_template
from app.core.tasks.broker import broker

logger = structlog.get_logger(__name__)


@broker.task
async def send_welcome_email_task(email: str, display_name: str) -> None:
    """Idempotent background task dispatching welcome email to newly registered users."""
    mailer = build_mailer(get_settings().smtp)
    html = render_template("welcome.html", {"display_name": display_name})
    await mailer.send(
        EmailMessage(
            to=email,
            subject="Welcome to Tulpar",
            text_body=f"Welcome to Tulpar, {display_name}!",
            html_body=html,
        )
    )
    logger.info("welcome_email_sent", email=email)
