from email.message import EmailMessage as StdEmailMessage

import aiosmtplib

from app.core.config import SMTPSettings
from app.core.mail.mailer import EmailMessage


class SMTPMailer:
    """Asynchronous SMTP email sender via aiosmtplib."""

    def __init__(self, settings: SMTPSettings) -> None:
        self._host = settings.host
        self._port = settings.port
        self._from = settings.from_email

    async def send(self, message: EmailMessage) -> None:
        msg = StdEmailMessage()
        msg["From"] = self._from
        msg["To"] = message.to
        msg["Subject"] = message.subject
        msg.set_content(message.text_body)
        if message.html_body:
            msg.add_alternative(message.html_body, subtype="html")
        await aiosmtplib.send(msg, hostname=self._host, port=self._port)
