from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.schemas import AskBody, NoteCreate
from app.core.deps import get_current_user
from app.core.errors import AppError
from app.db.models import KnowledgeChunk, MeetingNote, User
from app.db.session import get_db
from app.services.rag import (
    ask,
    generate_notes_from_transcript,
    rag_stats,
    reindex_note,
    search_knowledge_chunks,
)
from app.services.serializers import serialize_note

router = APIRouter(prefix="/notes", tags=["notes"])


class ImportBody(BaseModel):
    title: str
    text: str
    source: str = "import"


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


@router.get("/stats")
async def notes_stats(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await rag_stats(db, user.id)


@router.post("/ask")
async def ask_notes(
    body: AskBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ask(
        db,
        user.id,
        body.question,
        body.limit,
        meeting_note_id=body.meetingNoteId,
    )


@router.post("/search")
async def search_notes(
    body: AskBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    hits = await search_knowledge_chunks(
        db,
        user.id,
        body.question,
        8,
        meeting_note_id=body.meetingNoteId,
    )
    return {"hits": hits}


@router.post("/import", status_code=201)
async def import_document(
    body: ImportBody,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    note = MeetingNote(
        user_id=user.id,
        title=body.title,
        content=body.text,
        transcript=None,
        source=body.source or "import",
    )
    db.add(note)
    await db.flush()
    indexed = await reindex_note(db, note)
    await db.commit()
    await db.refresh(note)
    return {"note": serialize_note(note), "indexed": indexed}


@router.post("/import-file", status_code=201)
async def import_file(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    raw = await file.read()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AppError(400, "invalid_file", "Upload a UTF-8 text/markdown file") from exc
    title = (file.filename or "Imported document").rsplit(".", 1)[0]
    note = MeetingNote(
        user_id=user.id,
        title=title,
        content=text,
        source="import",
    )
    db.add(note)
    await db.flush()
    indexed = await reindex_note(db, note)
    await db.commit()
    await db.refresh(note)
    return {"note": serialize_note(note), "indexed": indexed}


@router.post("/", status_code=201)
async def create_note(
    body: NoteCreate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    transcript = (body.transcript or "").strip() or None
    content = (body.content or "").strip()
    if not content and not transcript:
        raise AppError(400, "validation_error", "Provide content or transcript")

    if transcript and (body.generate or not content):
        content = await generate_notes_from_transcript(body.title, transcript)
    elif not content:
        content = transcript or ""

    note = MeetingNote(
        user_id=user.id,
        event_id=body.eventId,
        title=body.title,
        content=content,
        transcript=transcript,
        source=body.source if not transcript else "transcript",
    )
    db.add(note)
    await db.flush()
    indexed = await reindex_note(db, note)
    await db.commit()
    await db.refresh(note)
    return {"note": serialize_note(note), "indexed": indexed}


@router.post("/{note_id}/reindex")
async def reindex(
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
    indexed = await reindex_note(db, note)
    await db.commit()
    return {"ok": True, "indexed": indexed}


@router.delete("/{note_id}")
async def delete_note(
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
    await db.delete(note)
    await db.commit()
    return {"ok": True}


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
    chunk_count = (
        await db.execute(
            select(KnowledgeChunk).where(KnowledgeChunk.meeting_note_id == note.id)
        )
    ).scalars().all()
    payload = serialize_note(note)
    payload["chunkCount"] = len(chunk_count)
    return {"note": payload}
