from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: UUID
    email: str
    name: Optional[str] = None
    timezone: str
    workHoursStart: Optional[str] = None
    workHoursEnd: Optional[str] = None
    avatarUrl: Optional[str] = None

    model_config = {"from_attributes": True}


class CalendarOut(BaseModel):
    id: UUID
    provider: str
    name: Optional[str] = None
    isPrimary: bool
    lastSyncedAt: Optional[datetime] = None
    syncEnabled: bool


class ParsedIntent(BaseModel):
    intent: Literal[
        "schedule",
        "check_availability",
        "reschedule",
        "cancel",
        "focus_block",
        "unknown",
    ]
    title: Optional[str] = None
    attendees: list[str] = Field(default_factory=list)
    durationMinutes: Optional[int] = None
    date: Optional[str] = None
    time: Optional[str] = None
    startTime: Optional[str] = None
    endTime: Optional[str] = None
    confidence: float = 0.5
    notes: Optional[str] = None


class TimeSlot(BaseModel):
    start: str
    end: str
    score: float = 1.0


class EventCreate(BaseModel):
    title: str
    description: Optional[str] = None
    startTime: datetime
    endTime: datetime
    calendarId: Optional[UUID] = None
    location: Optional[str] = None
    attendees: list[dict[str, Any]] = Field(default_factory=list)
    isFocusBlock: bool = False
    createdByAi: bool = False
    isAllDay: bool = False


class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    startTime: Optional[datetime] = None
    endTime: Optional[datetime] = None
    location: Optional[str] = None
    isFocusBlock: Optional[bool] = None


class ParseRequestBody(BaseModel):
    text: str


class ProposeTimesBody(BaseModel):
    durationMinutes: int = 30
    from_: Optional[datetime] = Field(default=None, alias="from")
    to: Optional[datetime] = None
    attendees: list[str] = Field(default_factory=list)

    model_config = {"populate_by_name": True}


class ConfirmBody(BaseModel):
    meetingRequestId: UUID
    startTime: datetime
    endTime: datetime
    title: Optional[str] = None
    attendees: list[str] = Field(default_factory=list)
    isFocusBlock: bool = False


class NoteCreate(BaseModel):
    title: str
    content: Optional[str] = None
    eventId: Optional[UUID] = None
    transcript: Optional[str] = None
    source: str = "manual"
    generate: bool = True


class AskBody(BaseModel):
    question: str
    limit: int = 5
    meetingNoteId: Optional[UUID] = None


class SpeakBody(BaseModel):
    text: str


class UserPatch(BaseModel):
    name: Optional[str] = None
    timezone: Optional[str] = None
    workHoursStart: Optional[str] = None
    workHoursEnd: Optional[str] = None
    preferences: Optional[dict[str, Any]] = None


class PreferencesPatch(BaseModel):
    minMeetingGapMinutes: Optional[int] = None
    maxMeetingsPerDay: Optional[int] = None
    preferredMeetingDuration: Optional[int] = None
    noMeetingAfterTime: Optional[str] = None
    focusBlocksEnabled: Optional[bool] = None
    travelBufferMinutes: Optional[int] = None
    doNotDisturbHours: Optional[list[Any]] = None
    lunchTimeStart: Optional[str] = None
    lunchTimeEnd: Optional[str] = None
    preferredMeetingDays: Optional[list[Any]] = None
