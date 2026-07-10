import asyncio
import json
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import User
from app.db.session import get_db
from app.services import notifications as notif_svc
from app.services.redis_client import get_redis

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("/")
async def list_notifications(
    unread: bool | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    items = await notif_svc.list_notifications(
        db, user.id, unread_only=bool(unread)
    )
    return {"notifications": items}


@router.post("/{notification_id}/read")
async def read_one(
    notification_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    n = await notif_svc.mark_notification_read(db, user.id, notification_id)
    if not n:
        raise AppError(404, "not_found", "Notification not found")
    return {"notification": n}


@router.post("/read-all")
async def read_all(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    count = await notif_svc.mark_all_notifications_read(db, user.id)
    return {"updated": count}


@router.get("/stream")
async def stream(
    request: Request,
    user: User = Depends(get_current_user),
):
    redis = await get_redis()
    channel = f"notifications:{user.id}"
    pubsub = redis.pubsub()
    await pubsub.subscribe(channel)

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                message = await pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=1.0
                )
                if message and message.get("type") == "message":
                    data = message.get("data")
                    yield f"data: {data if isinstance(data, str) else json.dumps(data)}\n\n"
                else:
                    yield ": keepalive\n\n"
                    await asyncio.sleep(0.5)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
