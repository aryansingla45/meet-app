"""Outbound email via Gmail API (preferred) or Gmail SMTP app password."""

from __future__ import annotations

import asyncio
import base64
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.security import decrypt_secret
from app.db.models import Calendar, CalendarProvider, Event, MeetingNote, User
from app.services.google_oauth import GOOGLE_SCOPES


def _build_message(
    *,
    to: list[str],
    subject: str,
    text_body: str,
    html_body: str | None = None,
    sender: str,
) -> MIMEMultipart:
    msg = MIMEMultipart("alternative")
    msg["To"] = ", ".join(to)
    msg["From"] = sender
    msg["Subject"] = subject
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    if html_body:
        msg.attach(MIMEText(html_body, "html", "utf-8"))
    return msg


def _send_via_gmail_api(credentials: Credentials, raw_message: bytes, user_id: str = "me") -> str:
    if credentials.expired and credentials.refresh_token:
        credentials.refresh(Request())
    service = build("gmail", "v1", credentials=credentials, cache_discovery=False)
    encoded = base64.urlsafe_b64encode(raw_message).decode("ascii")
    result = (
        service.users()
        .messages()
        .send(userId=user_id, body={"raw": encoded})
        .execute()
    )
    return str(result.get("id") or "")


def _send_via_smtp(msg: MIMEMultipart) -> None:
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as smtp:
        smtp.login(settings.gmail_sender_email, settings.gmail_app_password)
        smtp.send_message(msg)


def _system_credentials() -> Credentials | None:
    if not settings.gmail_api_mailbox_configured():
        return None
    return Credentials(
        token=None,
        refresh_token=settings.gmail_refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=GOOGLE_SCOPES,
    )


def _user_google_credentials(calendar: Calendar) -> Credentials:
    access_token = decrypt_secret(calendar.access_token) if calendar.access_token else None
    refresh_token = decrypt_secret(calendar.refresh_token) if calendar.refresh_token else None
    return Credentials(
        token=access_token,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=settings.google_client_id or None,
        client_secret=settings.google_client_secret or None,
        scopes=GOOGLE_SCOPES,
    )


async def send_email(
    db: AsyncSession,
    *,
    user: User,
    to: list[str],
    subject: str,
    text_body: str,
    html_body: str | None = None,
) -> dict[str, Any]:
    if not settings.email_on():
        return {"ok": False, "reason": "email_disabled"}
    recipients = [e.strip() for e in to if e and "@" in e]
    if not recipients:
        return {"ok": False, "reason": "no_recipients"}

    result = await db.execute(
        select(Calendar)
        .where(
            Calendar.user_id == user.id,
            Calendar.provider == CalendarProvider.google,
            Calendar.access_token.is_not(None),
        )
        .order_by(Calendar.is_primary.desc())
    )
    google_cal = result.scalars().first()

    sender = settings.gmail_sender_email or user.email
    msg = _build_message(
        to=recipients,
        subject=subject,
        text_body=text_body,
        html_body=html_body,
        sender=sender,
    )
    raw = msg.as_bytes()

    user_api_error = "no_google_calendar"
    if google_cal and google_cal.refresh_token:
        try:
            creds = _user_google_credentials(google_cal)
            message_id = await asyncio.to_thread(_send_via_gmail_api, creds, raw)
            return {"ok": True, "via": "gmail_api_user", "messageId": message_id}
        except Exception as exc:  # noqa: BLE001 — try next transport
            user_api_error = str(exc)

    system_error = "not_configured"
    system = _system_credentials()
    if system:
        try:
            message_id = await asyncio.to_thread(_send_via_gmail_api, system, raw)
            return {"ok": True, "via": "gmail_api_mailbox", "messageId": message_id}
        except Exception as exc:  # noqa: BLE001
            system_error = str(exc)

    if settings.gmail_smtp_configured():
        try:
            smtp_msg = _build_message(
                to=recipients,
                subject=subject,
                text_body=text_body,
                html_body=html_body,
                sender=settings.gmail_sender_email,
            )
            await asyncio.to_thread(_send_via_smtp, smtp_msg)
            return {"ok": True, "via": "gmail_smtp"}
        except Exception as exc:  # noqa: BLE001
            return {
                "ok": False,
                "reason": "smtp_failed",
                "error": str(exc)[:300],
                "userApiError": user_api_error,
                "systemError": system_error,
            }

    return {
        "ok": False,
        "reason": "no_gmail_transport",
        "userApiError": user_api_error,
        "systemError": system_error,
        "hint": "Connect Google with gmail.send, or set GMAIL_SENDER_EMAIL + GMAIL_APP_PASSWORD",
    }


def _render_post_meeting(
    *,
    user: User,
    note: MeetingNote,
    transcript: str,
    meeting_title: str | None,
    structured_summary: dict[str, Any] | None = None,
) -> tuple[str, str, str]:
    from app.services.meeting_summary import format_summary_email_html

    title = meeting_title or note.title or "Meeting notes"
    subject = f"Meeting notes: {title}"
    if structured_summary:
        text_body = note.content or transcript
        html = (
            f"<p>Hi {user.name or 'there'},</p>"
            f"<p>Your meeting bot finished. Summary and action items:</p>"
            f"{format_summary_email_html(title, structured_summary)}"
            f"<p>— Meet Assistant</p>"
        )
        text = (
            f"Hi {user.name or 'there'},\n\n"
            f"Meeting notes for “{title}”:\n\n"
            f"{text_body[:6000]}\n\n"
            f"— Meet Assistant\n"
        )
        return subject, text, html

    preview = (note.content or transcript or "").strip()
    if len(preview) > 4000:
        preview = preview[:4000] + "\n\n…(truncated)"
    text = (
        f"Hi {user.name or 'there'},\n\n"
        f"Your meeting bot finished capturing notes for “{title}”.\n\n"
        f"{preview}\n\n"
        f"— Meet Assistant\n"
    )
    html = (
        f"<p>Hi {user.name or 'there'},</p>"
        f"<p>Your meeting bot finished capturing notes for <strong>{title}</strong>.</p>"
        f"<pre style='white-space:pre-wrap;font-family:ui-monospace,monospace'>"
        f"{preview}</pre>"
        f"<p>— Meet Assistant</p>"
    )
    return subject, text, html


async def send_post_meeting_email(
    db: AsyncSession,
    *,
    user_id: Any,
    note: MeetingNote,
    transcript: str,
    event_id: Any | None = None,
    meeting_title: str | None = None,
    structured_summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    if not user:
        return {"ok": False, "reason": "user_not_found"}

    recipients = [user.email]
    title = meeting_title

    if event_id and settings.post_meeting_email_attendees.lower() != "false":
        event = (
            await db.execute(select(Event).where(Event.id == event_id))
        ).scalar_one_or_none()
        if event:
            title = title or event.title
            for att in event.attendees_json or []:
                if isinstance(att, dict) and att.get("email"):
                    email = str(att["email"]).lower()
                    if email not in {r.lower() for r in recipients}:
                        recipients.append(email)

    subject, text, html = _render_post_meeting(
        user=user,
        note=note,
        transcript=transcript,
        meeting_title=title,
        structured_summary=structured_summary,
    )
    return await send_email(
        db,
        user=user,
        to=recipients,
        subject=subject,
        text_body=text,
        html_body=html,
    )
