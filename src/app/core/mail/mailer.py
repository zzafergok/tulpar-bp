from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.core.config import SMTPSettings

_TEMPLATE_DIR = Path(__file__).parent / "templates"
_JINJA_ENV = Environment(
    loader=FileSystemLoader(_TEMPLATE_DIR),
    autoescape=select_autoescape(["html", "xml"]),
)


@dataclass(frozen=True, slots=True)
class EmailMessage:
    """Transactional outbound email payload."""

    to: str
    subject: str
    text_body: str
    html_body: str | None = None


class Mailer(Protocol):
    """Email transport protocol implemented by SMTPMailer and ConsoleMailer."""

    async def send(self, message: EmailMessage) -> None: ...


def render_template(name: str, context: dict[str, object]) -> str:
    """Render a Jinja2 HTML template safely with autoescape enabled."""
    return _JINJA_ENV.get_template(name).render(**context)


def build_mailer(settings: SMTPSettings) -> Mailer:
    """Select SMTPMailer when enabled, otherwise ConsoleMailer for local/dev."""
    if settings.enabled:
        from app.core.mail.smtp import SMTPMailer

        return SMTPMailer(settings)
    from app.core.mail.console import ConsoleMailer

    return ConsoleMailer()
