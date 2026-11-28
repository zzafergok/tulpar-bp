import structlog

from app.core.mail.mailer import EmailMessage

logger = structlog.get_logger(__name__)


class ConsoleMailer:
    """Development mailer logging messages cleanly without external SMTP traffic."""

    async def send(self, message: EmailMessage) -> None:
        logger.info(
            "email_dispatched_console",
            to=message.to,
            subject=message.subject,
        )
