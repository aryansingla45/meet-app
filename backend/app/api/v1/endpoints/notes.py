from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import AskBody, NoteCreate
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import KnowledgeChunk, MeetingNote, User
from app.db.session import get_db
from app.services.rag import ask, chunk_text, embed, search_knowledge_chunks
from app.services.serializers import serialize_note

router = APIRouter(prefix="/notes", tags=["notes"])


@router.get("/")
async def list_notes(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MeetingNote)
        .where(MeetingNote.user_id == user.id)
        .order_by(MeetingNote.created_at.desc())
        .limit(50)
    )
    notes = result.scalars().all()
    return {
        "notes": [
            {
                "id": str(n.id),
                "title": n.title,
                "source": n.source,
                "eventId": str(n.event_id) if n.event_id else None,
                "createdAt": n.created_at.isoformat() if n.created_at else None,
                "updatedAt": n.updated_at.isoformat() if n.updated_at else None,
            }
            for n in notes
        ]
    }


@router.post("/ask")
async def ask_notes(
    body: AskBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ask(db, user.id, body.question, body.limit)


@router.post("/search")
async def search_notes(
    body: AskBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hits = await search_knowledge_chunks(db, user.id, body.question, 8)
    return {"hits": hits}


@router.post("/", status_code=201)
async def create_note(
    body: NoteCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    note = MeetingNote(
        user_id=user.id,
        event_id=body.eventId,
        title=body.title,
        content=body.content,
        transcript=body.transcript,
        source=body.source if not body.transcript else "transcript",
    )
    db.add(note)
    await db.flush()

    indexed = 0
    for chunk in chunk_text(f"{note.title}\n\n{note.content}"):
        embedding = await embed(chunk)
        db.add(
            KnowledgeChunk(
                user_id=user.id,
                meeting_note_id=note.id,
                content=chunk,
                metadata_json={"title": note.title},
                embedding_json=embedding,
            )
        )
        indexed += 1

    await db.commit()
    await db.refresh(note)
    return {"note": serialize_note(note), "indexed": indexed}


@router.get("/{note_id}")
async def get_note(
    note_id: UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MeetingNote).where(
            MeetingNote.id == note_id, MeetingNote.user_id == user.id
        )
    )
    note = result.scalar_one_or_none()
    if not note:
        raise AppError(404, "not_found", "Note not found")
    return {"note": serialize_note(note)}
