"""Writing and sending emails."""

import logging
import smtplib
from collections.abc import Sequence
from email.message import EmailMessage
from email.utils import formataddr
from email.utils import formatdate
from email.utils import make_msgid
from html import escape

from komora.models import Notification
from komora.models import User
from komora.notifications import texts
from komora.settings import Settings

log = logging.getLogger(__name__)

_HTML = """<!doctype html>
<html lang="{language}"><body style="margin:0;padding:24px;background:#f6f8fc;color:#1c2438;\
font:16px/1.5 system-ui,-apple-system,'Segoe UI',Roboto,sans-serif">
<div style="max-width:520px;margin:0 auto;padding:24px;background:#fff;border-radius:12px">
<p style="margin:0 0 16px">{hello}</p>
{parts}
<p style="margin:24px 0 0;font-size:13px"><a href="{settings_url}" style="color:#5b6478">\
{settings}</a></p>
</div></body></html>"""

_HTML_PART = """<p style="margin:0 0 4px;font-size:18px;font-weight:600">{title}</p>
<p style="margin:0 0 12px">{text}</p>
<p style="margin:0 0 24px"><a href="{url}" style="display:inline-block;padding:10px 18px;\
background:#2855c5;color:#fff;border-radius:8px;text-decoration:none">{open}</a></p>"""


def write(notifications: Sequence[Notification], settings: Settings) -> EmailMessage:
    """One email about one or more notifications for the same person."""
    user = notifications[0].user
    language = user.language
    about = [
        (texts.title(n), texts.text(n, language), settings.public_url + texts.link(n))
        for n in notifications
    ]
    hello = texts.phrase(language, "email_hello", name=user.name)
    open_label = texts.phrase(language, "email_open")
    settings_label = texts.phrase(language, "email_settings")
    settings_url = f"{settings.public_url}/settings"

    message = EmailMessage()
    if len(about) == 1:
        title, text, _ = about[0]
        subject = f"{title}: {text}"
    else:
        subject = texts.phrase(language, "email_several", titles=", ".join(t for t, _, _ in about))
    message["Subject"] = subject if len(subject) <= 150 else f"{subject[:149]}…"
    message["From"] = formataddr(("Komora", settings.smtp_from))
    message["To"] = user.email
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain="komora")
    message["Auto-Submitted"] = "auto-generated"  # Keeps "out of office" replies away.
    plain = [f"{title}\n{text}\n{url}" for title, text, url in about]
    message.set_content("\n\n".join([hello, *plain, f"-- \n{settings_label}: {settings_url}"]))
    parts = "\n".join(
        _HTML_PART.format(title=escape(title), text=escape(text), url=escape(url), open=open_label)
        for title, text, url in about
    )
    message.add_alternative(
        _HTML.format(
            language=language,
            hello=escape(hello),
            parts=parts,
            settings=settings_label,
            settings_url=escape(settings_url),
        ),
        subtype="html",
    )
    return message


def write_test(user: User, settings: Settings) -> EmailMessage:
    """An email to an admin who is trying out the settings for the mail server."""
    message = EmailMessage()
    message["Subject"] = texts.phrase(user.language, "email_test")
    message["From"] = formataddr(("Komora", settings.smtp_from))
    message["To"] = user.email
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain="komora")
    message["Auto-Submitted"] = "auto-generated"
    message.set_content(texts.phrase(user.language, "email_test_text", url=settings.public_url))
    return message


def write_to_admin(user: User, settings: Settings, about: str, **values: str) -> EmailMessage:
    """An email to someone who runs this Komora. Its texts are about and about_text."""
    message = EmailMessage()
    message["Subject"] = texts.phrase(user.language, about)
    message["From"] = formataddr(("Komora", settings.smtp_from))
    message["To"] = user.email
    message["Date"] = formatdate()
    message["Message-ID"] = make_msgid(domain="komora")
    message["Auto-Submitted"] = "auto-generated"
    url = f"{settings.public_url}/admin"
    message.set_content(texts.phrase(user.language, f"{about}_text", url=url, **values))
    return message


def send(messages: Sequence[EmailMessage], settings: Settings, strict: bool = False) -> int:
    """Send emails, waiting for the mail server, so call it in a thread.

    Returns how many are done with. That is fewer than all if the server stopped answering.
    With strict, any email that the server refuses is an error.
    """
    assert settings.smtp_host
    connect = smtplib.SMTP_SSL if settings.smtp_tls else smtplib.SMTP
    done = 0
    try:
        with connect(settings.smtp_host, settings.smtp_port, timeout=30) as server:
            if not settings.smtp_tls:
                server.ehlo_or_helo_if_needed()
                # A mail server next door may have no encryption, but passwords are never sent then.
                if settings.smtp_password or server.has_extn("starttls"):
                    server.starttls()
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password.get_secret_value())
            for message in messages:
                try:
                    server.send_message(message)
                except (
                    smtplib.SMTPRecipientsRefused,
                    smtplib.SMTPDataError,
                    smtplib.SMTPNotSupportedError,  # The address has letters like ї.
                ) as error:
                    if strict:
                        raise
                    # Trying it again would only keep the ones after it waiting.
                    log.warning("The mail server refused an email: %s", type(error).__name__)
                done += 1
    except OSError, smtplib.SMTPException:
        if not done:
            raise
        log.exception("The mail server stopped answering")
    return done
