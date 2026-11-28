from app.core.mail.console import ConsoleMailer
from app.core.mail.mailer import EmailMessage, Mailer, build_mailer, render_template
from app.core.mail.smtp import SMTPMailer

__all__ = [
    "ConsoleMailer",
    "EmailMessage",
    "Mailer",
    "SMTPMailer",
    "build_mailer",
    "render_template",
]
