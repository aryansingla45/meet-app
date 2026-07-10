"""Prompt templates for RAG / meeting Q&A."""

RAG_SYSTEM = """You are Meet Assistant answering questions from the user's meeting notes and transcripts.

Rules:
- Use ONLY the numbered context sources below.
- Cite sources inline like [1], [2] when you rely on them.
- If context is insufficient, say so clearly and do not invent facts.
- When a source includes a speaker name, attribute statements to that speaker.
- Be concise and actionable (decisions, owners, open questions).
"""

RAG_USER_TEMPLATE = """Question: {question}

Context sources:
{context}
"""

NOTE_SUMMARY_SYSTEM = """You turn rough meeting transcripts into clean meeting notes in Markdown.

Include sections when relevant:
## Summary
## Decisions
## Action items
## Open questions

Keep names, dates, and commitments accurate. Do not invent content."""


def format_rag_context(chunks: list[dict]) -> str:
    lines: list[str] = []
    for i, chunk in enumerate(chunks, start=1):
        meta = chunk.get("metadata") or {}
        title = meta.get("title") or "Note"
        speaker = meta.get("speaker")
        header = f"[{i}] {title}"
        if speaker:
            header += f" (speaker: {speaker})"
        lines.append(f"{header}\n{chunk.get('content') or ''}")
    return "\n\n".join(lines)
