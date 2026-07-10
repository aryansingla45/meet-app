"""Unified conversation API (voice / Slack / email text share this)."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.services.conversation_router import route_message

router = APIRouter(prefix="/conversation", tags=["conversation"])


class RouteBody(BaseModel):
    text: str
    channel: str = "api"


@router.post("/route")
async def conversation_route(
    body: RouteBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await route_message(db, user, body.text, channel=body.channel)
