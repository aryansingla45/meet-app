import enum
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class CalendarProvider(str, enum.Enum):
    google = "google"
    outlook = "outlook"
    caldav = "caldav"


class AttendeeResponseStatus(str, enum.Enum):
    accepted = "accepted"
    declined = "declined"
    tentative = "tentative"
    no_response = "no_response"


class MeetingRequestStatus(str, enum.Enum):
    pending = "pending"
    parsed = "parsed"
    confirmed = "confirmed"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class SubscriptionTier(str, enum.Enum):
    free = "free"
    pro = "pro"
    enterprise = "enterprise"


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    password_hash: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    timezone: Mapped[str] = mapped_column(String, default="UTC")
    language: Mapped[str] = mapped_column(String, default="en")
    work_hours_start: Mapped[str] = mapped_column(String, default="09:00")
    work_hours_end: Mapped[str] = mapped_column(String, default="17:00")
    preferences_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    subscription_tier: Mapped[SubscriptionTier] = mapped_column(
        Enum(SubscriptionTier, name="SubscriptionTier", create_constraint=False),
        default=SubscriptionTier.free,
    )
    org_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    google_id: Mapped[Optional[str]] = mapped_column(String, unique=True, nullable=True)
    avatar_url: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    email_verification_token: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    email_verification_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    calendars: Mapped[list["Calendar"]] = relationship(back_populates="user")
    scheduling_preferences: Mapped[Optional["SchedulingPreferences"]] = relationship(
        back_populates="user", uselist=False
    )
    meeting_requests: Mapped[list["MeetingRequest"]] = relationship(back_populates="user")
    notifications: Mapped[list["Notification"]] = relationship(back_populates="user")
    meeting_notes: Mapped[list["MeetingNote"]] = relationship(back_populates="user")
    knowledge_chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="user")
    bot_sessions: Mapped[list["BotSession"]] = relationship(back_populates="user")


class Calendar(Base):
    __tablename__ = "calendars"
    __table_args__ = (
        UniqueConstraint("provider", "external_calendar_id"),
        Index("calendars_user_id_idx", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    external_calendar_id: Mapped[str] = mapped_column(String, nullable=False)
    provider: Mapped[CalendarProvider] = mapped_column(
        Enum(CalendarProvider, name="CalendarProvider", create_constraint=False)
    )
    access_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    refresh_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    token_expiry: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    sync_state: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    name: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    webhook_subscription_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    webhook_resource_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    webhook_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    webhook_client_state: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="calendars")
    events: Mapped[list["Event"]] = relationship(back_populates="calendar")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        Index("events_calendar_time_idx", "calendar_id", "start_time", "end_time"),
        Index("events_created_by_ai_idx", "created_by_ai"),
        Index("events_is_focus_block_idx", "is_focus_block"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    calendar_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("calendars.id", ondelete="CASCADE")
    )
    external_event_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_all_day: Mapped[bool] = mapped_column(Boolean, default=False)
    location: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    attendees_json: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    organizer: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    rrule: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_by_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    is_focus_block: Mapped[bool] = mapped_column(Boolean, default=False)
    color_tag: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    last_synced_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    calendar: Mapped["Calendar"] = relationship(back_populates="events")
    attendees: Mapped[list["EventAttendee"]] = relationship(back_populates="event")
    meeting_notes: Mapped[list["MeetingNote"]] = relationship(back_populates="event")
    bot_sessions: Mapped[list["BotSession"]] = relationship(back_populates="event")


class EventAttendee(Base):
    __tablename__ = "event_attendees"
    __table_args__ = (
        UniqueConstraint("event_id", "attendee_email"),
        Index("event_attendees_event_email_idx", "event_id", "attendee_email"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="CASCADE")
    )
    attendee_email: Mapped[str] = mapped_column(String, nullable=False)
    response_status: Mapped[AttendeeResponseStatus] = mapped_column(
        Enum(
            AttendeeResponseStatus,
            name="AttendeeResponseStatus",
            create_constraint=False,
        ),
        default=AttendeeResponseStatus.no_response,
    )
    is_organizer: Mapped[bool] = mapped_column(Boolean, default=False)
    is_optional: Mapped[bool] = mapped_column(Boolean, default=False)
    free_busy_status: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    event: Mapped["Event"] = relationship(back_populates="attendees")


class SchedulingPreferences(Base):
    __tablename__ = "scheduling_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), unique=True
    )
    min_meeting_gap_minutes: Mapped[int] = mapped_column(Integer, default=15)
    max_meetings_per_day: Mapped[int] = mapped_column(Integer, default=8)
    preferred_meeting_duration: Mapped[int] = mapped_column(Integer, default=30)
    no_meeting_after_time: Mapped[str] = mapped_column(String, default="17:00")
    do_not_disturb_hours: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    travel_buffer_minutes: Mapped[int] = mapped_column(Integer, default=0)
    lunch_time_start: Mapped[str] = mapped_column(String, default="12:00")
    lunch_time_end: Mapped[str] = mapped_column(String, default="13:00")
    preferred_meeting_days: Mapped[list[Any]] = mapped_column(
        JSONB, default=lambda: [1, 2, 3, 4, 5]
    )
    focus_blocks_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="scheduling_preferences")


class MeetingRequest(Base):
    __tablename__ = "meeting_requests"
    __table_args__ = (Index("meeting_requests_user_created_idx", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    request_text: Mapped[str] = mapped_column(Text, nullable=False)
    request_type: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    parsed_intent: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[MeetingRequestStatus] = mapped_column(
        Enum(MeetingRequestStatus, name="MeetingRequestStatus", create_constraint=False),
        default=MeetingRequestStatus.pending,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    processing_time_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="meeting_requests")


class ConversationSession(Base):
    __tablename__ = "conversation_sessions"
    __table_args__ = (
        Index("conversation_sessions_user_started_idx", "user_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    session_type: Mapped[str] = mapped_column(String, default="chat")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    message_count: Mapped[int] = mapped_column(Integer, default=0)
    context_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("audit_logs_user_created_idx", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String, nullable=False)
    resource_type: Mapped[str] = mapped_column(String, nullable=False)
    resource_id: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    changes_json: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("notifications_user_created_idx", "user_id", "created_at"),
        Index("notifications_user_read_idx", "user_id", "read_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    type: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str] = mapped_column(String, nullable=False)
    body: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    read_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="notifications")


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    __table_args__ = (
        UniqueConstraint("user_id", "key"),
        Index("idempotency_keys_created_idx", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    key: Mapped[str] = mapped_column(String, nullable=False)
    method: Mapped[str] = mapped_column(String, nullable=False)
    path: Mapped[str] = mapped_column(String, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MeetingNote(Base):
    __tablename__ = "meeting_notes"
    __table_args__ = (Index("meeting_notes_user_created_idx", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    transcript: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    source: Mapped[str] = mapped_column(String, default="manual")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="meeting_notes")
    event: Mapped[Optional["Event"]] = relationship(back_populates="meeting_notes")
    chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="meeting_note")


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    __table_args__ = (
        Index("knowledge_chunks_user_idx", "user_id"),
        Index("knowledge_chunks_note_idx", "meeting_note_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    meeting_note_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_notes.id", ondelete="CASCADE"),
        nullable=True,
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    embedding_json: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="knowledge_chunks")
    meeting_note: Mapped[Optional["MeetingNote"]] = relationship(back_populates="chunks")


class MeetingPlatform(str, enum.Enum):
    google_meet = "google_meet"
    zoom = "zoom"
    teams = "teams"
    unknown = "unknown"
    simulated = "simulated"


class BotSessionStatus(str, enum.Enum):
    queued = "queued"
    joining = "joining"
    waiting_admission = "waiting_admission"
    connected = "connected"
    recording = "recording"
    transcribing = "transcribing"
    summarizing = "summarizing"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    # Legacy values (still readable from older rows)
    in_meeting = "in_meeting"
    processing = "processing"
    done = "done"


class BotFleetNode(Base):
    __tablename__ = "bot_fleet_nodes"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    name: Mapped[str] = mapped_column(String, nullable=False)
    platform: Mapped[MeetingPlatform] = mapped_column(
        Enum(MeetingPlatform, name="MeetingPlatform", create_constraint=False),
        default=MeetingPlatform.simulated,
    )
    capacity: Mapped[int] = mapped_column(Integer, default=1)
    active_sessions: Mapped[int] = mapped_column(Integer, default=0)
    is_online: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    sessions: Mapped[list["BotSession"]] = relationship(back_populates="fleet_node")


class BotSession(Base):
    __tablename__ = "bot_sessions"
    __table_args__ = (
        Index("bot_sessions_user_created_idx", "user_id", "created_at"),
        Index("bot_sessions_status_idx", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE")
    )
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), ForeignKey("events.id", ondelete="SET NULL"), nullable=True
    )
    fleet_node_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bot_fleet_nodes.id", ondelete="SET NULL"),
        nullable=True,
    )
    platform: Mapped[MeetingPlatform] = mapped_column(
        Enum(MeetingPlatform, name="MeetingPlatform", create_constraint=False),
        default=MeetingPlatform.simulated,
    )
    meeting_url: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[BotSessionStatus] = mapped_column(
        Enum(BotSessionStatus, name="BotSessionStatus", create_constraint=False),
        default=BotSessionStatus.queued,
    )
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    joined_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    left_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    meeting_note_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("meeting_notes.id", ondelete="SET NULL"),
        nullable=True,
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
        server_default=func.now(),
        nullable=False,
    )

    user: Mapped["User"] = relationship(back_populates="bot_sessions")
    event: Mapped[Optional["Event"]] = relationship(back_populates="bot_sessions")
    fleet_node: Mapped[Optional["BotFleetNode"]] = relationship(back_populates="sessions")
    recording: Mapped[Optional["BotRecording"]] = relationship(
        back_populates="session", uselist=False
    )
    transcript: Mapped[Optional["BotTranscript"]] = relationship(
        back_populates="session", uselist=False
    )


class BotRecording(Base):
    __tablename__ = "bot_recordings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bot_sessions.id", ondelete="CASCADE"),
        unique=True,
    )
    storage_uri: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str] = mapped_column(String, default="audio/wav")
    duration_seconds: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    bytes_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["BotSession"] = relationship(back_populates="recording")


class BotTranscript(Base):
    __tablename__ = "bot_transcripts"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("bot_sessions.id", ondelete="CASCADE"),
        unique=True,
    )
    full_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    language: Mapped[str] = mapped_column(String, default="en")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    session: Mapped["BotSession"] = relationship(back_populates="transcript")
    segments: Mapped[list["BotTranscriptSegment"]] = relationship(
        back_populates="transcript"
    )


class BotTranscriptSegment(Base):
    __tablename__ = "bot_transcript_segments"
    __table_args__ = (Index("bot_transcript_segments_transcript_idx", "transcript_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("bot_transcripts.id", ondelete="CASCADE")
    )
    speaker: Mapped[str] = mapped_column(String, default="Speaker")
    text: Mapped[str] = mapped_column(Text, nullable=False)
    start_ms: Mapped[int] = mapped_column(Integer, default=0)
    end_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    transcript: Mapped["BotTranscript"] = relationship(back_populates="segments")
