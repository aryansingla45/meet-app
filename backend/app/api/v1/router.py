from fastapi import APIRouter

from app.api.v1.endpoints import (
    analytics,
    auth,
    calendars,
    events,
    health,
    notes,
    notifications,
    scheduling,
    slack,
    users,
    voice,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(calendars.router)
api_router.include_router(events.router)
api_router.include_router(scheduling.router)
api_router.include_router(users.router)
api_router.include_router(notifications.router)
api_router.include_router(analytics.router)
api_router.include_router(voice.router)
api_router.include_router(notes.router)
api_router.include_router(slack.router)
