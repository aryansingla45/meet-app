import hashlib
import math
from typing import Any

from openai import AsyncOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import KnowledgeChunk

HASH_VECTOR_SIZE = 256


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


async def search_knowledge_chunks(
    db: AsyncSession,
    user_id: Any,
    question: str,
    limit: int = 5,
) -> list[dict[str, Any]]:
    query_embedding = await embed(question)
    result = await db.execute(select(KnowledgeChunk).where(KnowledgeChunk.user_id == user_id))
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
) -> dict[str, Any]:
    chunks = await search_knowledge_chunks(db, user_id, question, limit)
    context = "\n\n".join(item["content"] for item in chunks)
    if not chunks:
        return {"answer": "I could not find relevant notes for that question.", "sources": []}

    if not settings.openai_configured():
        return {
            "answer": context[:1200],
            "sources": chunks,
        }

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        messages=[
            {
                "role": "system",
                "content": "Answer using only the supplied meeting-note context. Say when context is insufficient.",
            },
            {
                "role": "user",
                "content": f"Question: {question}\n\nContext:\n{context}",
            },
        ],
    )
    return {
        "answer": response.choices[0].message.content or "",
        "sources": chunks,
    }
