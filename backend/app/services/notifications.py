import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Notification
from app.services.redis_client import get_redis
from app.services.serializers import serialize_notification


async def publish_notification(notification: Notification | dict[str, Any]) -> None:
    payload = (
        serialize_notification(notification)
        if isinstance(notification, Notification)
        else notification
    )
    redis = await get_redis()
    await redis.publish(f"notifications:{payload['userId']}", json.dumps(payload))


async def create_notification(
    db: AsyncSession,
    user_id: Any,
    type: str,
    title: str,
    body: str | None = None,
    payload: dict[str, Any] | None = None,
    publish: bool = True,
) -> dict[str, Any] | None:
    # Respect per-user notification preferences
    from app.db.models import User

    user = (
        await db.execute(select(User).where(User.id == user_id))
    ).scalar_one_or_none()
    notif_prefs = ((user.preferences_json or {}).get("notifications") if user else None) or {}
    if notif_prefs.get("inApp") is False:
        return None
    if type.startswith("bot.") and notif_prefs.get("botDone") is False and type != "bot.failed":
        return None

    notification = Notification(
        user_id=user_id,
        type=type,
        title=title,
        body=body,
        payload_json=payload or {},
    )
    db.add(notification)
    await db.commit()
    await db.refresh(notification)
    serialized = serialize_notification(notification)
    if publish:
        try:
            await publish_notification(serialized)
        except Exception:  # noqa: BLE001
            pass
    return serialized


async def list_notifications(
    db: AsyncSession,
    user_id: Any,
    unread_only: bool = False,
    limit: int = 50,
    offset: int = 0,
) -> list[dict[str, Any]]:
    query = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if unread_only:
        query = query.where(Notification.read_at.is_(None))
    result = await db.execute(query)
    return [serialize_notification(item) for item in result.scalars().all()]


async def mark_notification_read(
    db: AsyncSession,
    user_id: Any,
    notification_id: Any,
) -> dict[str, Any] | None:
    result = await db.execute(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    notification = result.scalar_one_or_none()
    if not notification:
        return None
    notification.read_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(notification)
    return serialize_notification(notification)


async def mark_all_notifications_read(db: AsyncSession, user_id: Any) -> int:
    result = await db.execute(
        select(Notification).where(
            Notification.user_id == user_id,
            Notification.read_at.is_(None),
        )
    )
    notifications = list(result.scalars().all())
    now = datetime.now(timezone.utc)
    for notification in notifications:
        notification.read_at = now
    await db.commit()
    return len(notifications)
