from datetime import datetime
from enum import Enum
from typing import Any

from app.db.models import Calendar, Event, MeetingNote, MeetingRequest, Notification, User


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _value(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    return value


def _id(value: Any) -> str | None:
    return str(value) if value is not None else None


def serialize_user(user: User) -> dict[str, Any]:
    return {
        "id": _id(user.id),
        "email": user.email,
        "name": user.name,
        "timezone": user.timezone,
        "language": user.language,
        "workHoursStart": user.work_hours_start,
        "workHoursEnd": user.work_hours_end,
        "preferences": user.preferences_json or {},
        "subscriptionTier": _value(user.subscription_tier),
        "orgId": _id(user.org_id),
        "googleId": user.google_id,
        "avatarUrl": user.avatar_url,
        "emailVerified": is_email_verified(user),
        "createdAt": _iso(user.created_at),
        "updatedAt": _iso(user.updated_at),
    }


def serialize_calendar(calendar: Calendar) -> dict[str, Any]:
    return {
        "id": _id(calendar.id),
        "userId": _id(calendar.user_id),
        "externalCalendarId": calendar.external_calendar_id,
        "provider": _value(calendar.provider),
        "name": calendar.name,
        "lastSyncedAt": _iso(calendar.last_synced_at),
        "isPrimary": calendar.is_primary,
        "syncEnabled": calendar.sync_enabled,
        "webhookExpiresAt": _iso(calendar.webhook_expires_at),
        "webhookActive": bool(
            calendar.webhook_subscription_id and calendar.webhook_expires_at
        ),
        "createdAt": _iso(calendar.created_at),
        "updatedAt": _iso(calendar.updated_at),
    }


def serialize_event(event: Event) -> dict[str, Any]:
    return {
        "id": _id(event.id),
        "calendarId": _id(event.calendar_id),
        "externalEventId": event.external_event_id,
        "title": event.title,
        "description": event.description,
        "startTime": _iso(event.start_time),
        "endTime": _iso(event.end_time),
        "isAllDay": event.is_all_day,
        "location": event.location,
        "attendees": event.attendees_json or [],
        "organizer": event.organizer,
        "rrule": event.rrule,
        "createdByAi": event.created_by_ai,
        "isFocusBlock": event.is_focus_block,
        "colorTag": event.color_tag,
        "lastSyncedAt": _iso(event.last_synced_at),
        "createdAt": _iso(event.created_at),
        "updatedAt": _iso(event.updated_at),
    }


def serialize_notification(notification: Notification) -> dict[str, Any]:
    return {
        "id": _id(notification.id),
        "userId": _id(notification.user_id),
        "type": notification.type,
        "title": notification.title,
        "body": notification.body,
        "payload": notification.payload_json or {},
        "readAt": _iso(notification.read_at),
        "createdAt": _iso(notification.created_at),
    }


def serialize_meeting_request(request: MeetingRequest) -> dict[str, Any]:
    return {
        "id": _id(request.id),
        "userId": _id(request.user_id),
        "requestText": request.request_text,
        "requestType": request.request_type,
        "parsedIntent": request.parsed_intent,
        "createdEventId": _id(request.created_event_id),
        "status": _value(request.status),
        "errorMessage": request.error_message,
        "processingTimeMs": request.processing_time_ms,
        "createdAt": _iso(request.created_at),
        "updatedAt": _iso(request.updated_at),
    }


def serialize_note(note: MeetingNote) -> dict[str, Any]:
    return {
        "id": _id(note.id),
        "userId": _id(note.user_id),
        "eventId": _id(note.event_id),
        "title": note.title,
        "content": note.content,
        "transcript": note.transcript,
        "source": note.source,
        "createdAt": _iso(note.created_at),
        "updatedAt": _iso(note.updated_at),
    }


def serialize_preferences(prefs: Any) -> dict[str, Any] | None:
    if prefs is None:
        return None
    return {
        "id": _id(prefs.id),
        "userId": _id(prefs.user_id),
        "minMeetingGapMinutes": prefs.min_meeting_gap_minutes,
        "maxMeetingsPerDay": prefs.max_meetings_per_day,
        "preferredMeetingDuration": prefs.preferred_meeting_duration,
        "noMeetingAfterTime": prefs.no_meeting_after_time,
        "doNotDisturbHours": prefs.do_not_disturb_hours or [],
        "travelBufferMinutes": prefs.travel_buffer_minutes,
        "lunchTimeStart": prefs.lunch_time_start,
        "lunchTimeEnd": prefs.lunch_time_end,
        "preferredMeetingDays": prefs.preferred_meeting_days or [],
        "focusBlocksEnabled": prefs.focus_blocks_enabled,
        "updatedAt": _iso(prefs.updated_at),
    }
