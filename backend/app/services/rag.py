"""Knowledge indexing, semantic search (pgvector + JSON fallback), and RAG ask."""

from __future__ import annotations

import hashlib
import math
from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import KnowledgeChunk, MeetingNote
from app.services.prompts.rag import (
    NOTE_SUMMARY_SYSTEM,
    RAG_SYSTEM,
    RAG_USER_TEMPLATE,
    format_rag_context,
)

HASH_VECTOR_SIZE = 256
OPENAI_EMBED_DIM = 1536
_PGVECTOR_READY: bool | None = None


def chunk_text(text: str, chunk_size: int = 900, overlap: int = 120) -> list[str]:
    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        if current and current_len + len(word) + 1 > chunk_size:
            chunks.append(" ".join(current))
            overlap_words: list[str] = []
            overlap_len = 0
            for item in reversed(current):
                if overlap_len + len(item) + 1 > overlap:
                    break
                overlap_words.insert(0, item)
                overlap_len += len(item) + 1
            current = overlap_words
            current_len = overlap_len
        current.append(word)
        current_len += len(word) + 1
    if current:
        chunks.append(" ".join(current))
    return chunks


def _hash_embedding(text: str) -> list[float]:
    vector = [0.0] * HASH_VECTOR_SIZE
    for token in text.lower().split():
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:2], "big") % HASH_VECTOR_SIZE
        sign = 1.0 if digest[2] % 2 == 0 else -1.0
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [value / norm for value in vector]


def _vector_literal(values: list[float]) -> str:
    return "[" + ",".join(f"{float(v):.8f}" for v in values) + "]"


async def embed(text: str) -> list[float]:
    if not settings.openai_configured():
        return _hash_embedding(text)
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=text,
    )
    return list(response.data[0].embedding)


def cosine_similarity(left: list[Any], right: list[Any]) -> float:
    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    dot = sum(float(left[i]) * float(right[i]) for i in range(size))
    left_norm = math.sqrt(sum(float(value) * float(value) for value in left[:size]))
    right_norm = math.sqrt(sum(float(value) * float(value) for value in right[:size]))
    if not left_norm or not right_norm:
        return 0.0
    return dot / (left_norm * right_norm)


async def ensure_pgvector(db: AsyncSession) -> bool:
    """Enable extension + embedding column when Postgres has pgvector."""
    global _PGVECTOR_READY
    if _PGVECTOR_READY is not None:
        return _PGVECTOR_READY
    try:
        await db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await db.execute(
            text(
                f"ALTER TABLE knowledge_chunks "
                f"ADD COLUMN IF NOT EXISTS embedding vector({OPENAI_EMBED_DIM})"
            )
        )
        await db.commit()
        _PGVECTOR_READY = True
    except Exception:  # noqa: BLE001 — fall back to JSON cosine
        await db.rollback()
        _PGVECTOR_READY = False
    return _PGVECTOR_READY


async def index_chunks(
    db: AsyncSession,
    *,
    user_id: Any,
    meeting_note_id: Any | None,
    pieces: list[dict[str, Any]],
) -> int:
    """Index content pieces. Each piece: {content, metadata?}."""
    use_vector = settings.openai_configured() and await ensure_pgvector(db)
    count = 0
    for piece in pieces:
        content = (piece.get("content") or "").strip()
        if not content:
            continue
        embedding = await embed(content)
        chunk = KnowledgeChunk(
            user_id=user_id,
            meeting_note_id=meeting_note_id,
            content=content,
            metadata_json=piece.get("metadata") or {},
            embedding_json=embedding,
        )
        db.add(chunk)
        await db.flush()
        if use_vector and len(embedding) == OPENAI_EMBED_DIM:
            await db.execute(
                text(
                    "UPDATE knowledge_chunks SET embedding = CAST(:vec AS vector) "
                    "WHERE id = CAST(:id AS uuid)"
                ),
                {"vec": _vector_literal(embedding), "id": str(chunk.id)},
            )
        count += 1
    return count


async def reindex_note(db: AsyncSession, note: MeetingNote) -> int:
    await db.execute(
        delete(KnowledgeChunk).where(KnowledgeChunk.meeting_note_id == note.id)
    )
    pieces = [
        {
            "content": chunk,
            "metadata": {"title": note.title, "source": note.source},
        }
        for chunk in chunk_text(f"{note.title}\n\n{note.content}")
    ]
    if note.transcript and note.transcript.strip() not in note.content:
        for chunk in chunk_text(note.transcript):
            pieces.append(
                {
                    "content": chunk,
                    "metadata": {
                        "title": note.title,
                        "source": note.source,
                        "kind": "transcript",
                    },
                }
            )
    return await index_chunks(
        db, user_id=note.user_id, meeting_note_id=note.id, pieces=pieces
    )


async def search_knowledge_chunks(
    db: AsyncSession,
    user_id: Any,
    question: str,
    limit: int = 5,
    *,
    meeting_note_id: Any | None = None,
) -> list[dict[str, Any]]:
    query_embedding = await embed(question)
    use_vector = (
        settings.openai_configured()
        and len(query_embedding) == OPENAI_EMBED_DIM
        and await ensure_pgvector(db)
    )

    if use_vector:
        params: dict[str, Any] = {
            "uid": str(user_id),
            "vec": _vector_literal(query_embedding),
            "lim": limit,
        }
        sql = """
            SELECT id, meeting_note_id, content, metadata_json,
                   1 - (embedding <=> CAST(:vec AS vector)) AS score
            FROM knowledge_chunks
            WHERE user_id = CAST(:uid AS uuid)
              AND embedding IS NOT NULL
        """
        if meeting_note_id:
            sql += " AND meeting_note_id = CAST(:nid AS uuid)"
            params["nid"] = str(meeting_note_id)
        sql += " ORDER BY embedding <=> CAST(:vec AS vector) LIMIT :lim"
        rows = (await db.execute(text(sql), params)).mappings().all()
        if rows:
            return [
                {
                    "id": str(row["id"]),
                    "meetingNoteId": str(row["meeting_note_id"])
                    if row["meeting_note_id"]
                    else None,
                    "content": row["content"],
                    "metadata": row["metadata_json"] or {},
                    "score": round(float(row["score"] or 0), 4),
                }
                for row in rows
            ]

    # JSON cosine fallback (hash embeddings / empty vector column)
    stmt = select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id)
    if meeting_note_id:
        stmt = stmt.where(KnowledgeChunk.meeting_note_id == meeting_note_id)
    result = await db.execute(stmt)
    scored: list[tuple[float, KnowledgeChunk]] = []
    for chunk in result.scalars().all():
        score = cosine_similarity(query_embedding, chunk.embedding_json or [])
        scored.append((score, chunk))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [
        {
            "id": str(chunk.id),
            "meetingNoteId": str(chunk.meeting_note_id) if chunk.meeting_note_id else None,
            "content": chunk.content,
            "metadata": chunk.metadata_json or {},
            "score": round(score, 4),
        }
        for score, chunk in scored[:limit]
    ]


async def ask(
    db: AsyncSession,
    user_id: Any,
    question: str,
    limit: int = 5,
    *,
    meeting_note_id: Any | None = None,
    extra_context: str | None = None,
) -> dict[str, Any]:
    chunks = await search_knowledge_chunks(
        db, user_id, question, limit, meeting_note_id=meeting_note_id
    )
    if extra_context:
        chunks = [
            {
                "id": "live",
                "meetingNoteId": None,
                "content": extra_context[:6000],
                "metadata": {"title": "Live / session transcript", "kind": "live"},
                "score": 1.0,
            },
            *chunks,
        ][: limit + 1]

    if not chunks:
        return {
            "answer": "I could not find relevant notes for that question.",
            "sources": [],
            "engine": "none",
        }

    context = format_rag_context(chunks)
    if not settings.openai_configured():
        return {
            "answer": context[:1200],
            "sources": chunks,
            "engine": "context_only",
        }

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        messages=[
            {"role": "system", "content": RAG_SYSTEM},
            {
                "role": "user",
                "content": RAG_USER_TEMPLATE.format(
                    question=question, context=context
                ),
            },
        ],
    )
    return {
        "answer": response.choices[0].message.content or "",
        "sources": chunks,
        "engine": "openai",
    }


async def generate_notes_from_transcript(title: str, transcript: str) -> str:
    """LLM summary notes, or structured fallback without OpenAI."""
    if not transcript.strip():
        return f"# {title}\n\n(No transcript provided.)\n"
    if not settings.openai_configured():
        return (
            f"# {title}\n\n## Transcript\n\n{transcript.strip()}\n"
        )
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        messages=[
            {"role": "system", "content": NOTE_SUMMARY_SYSTEM},
            {
                "role": "user",
                "content": f"Title: {title}\n\nTranscript:\n{transcript}",
            },
        ],
    )
    return response.choices[0].message.content or transcript


async def rag_stats(db: AsyncSession, user_id: Any) -> dict[str, Any]:
    result = await db.execute(
        select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id)
    )
    chunks = list(result.scalars().all())
    pg = await ensure_pgvector(db)
    with_vector = 0
    if pg:
        row = (
            await db.execute(
                text(
                    "SELECT COUNT(*) FROM knowledge_chunks "
                    "WHERE user_id = CAST(:uid AS uuid) AND embedding IS NOT NULL"
                ),
                {"uid": str(user_id)},
            )
        ).scalar()
        with_vector = int(row or 0)
    return {
        "chunkCount": len(chunks),
        "pgvectorReady": pg,
        "vectorIndexedCount": with_vector,
        "embeddingModel": (
            "text-embedding-3-small" if settings.openai_configured() else "hash-256"
        ),
    }
