"""Structured meeting summaries with action items for email and notes."""

from __future__ import annotations

import json
import re
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings

SUMMARY_SYSTEM = (
    "You summarize meeting transcripts for busy professionals. "
    "Return strict JSON with keys: summary (string), keyDecisions (array of strings), "
    "actionItems (array of {owner, task, dueDate optional}), followUps (array of strings)."
)


def _fallback_summary(title: str, transcript: str) -> dict[str, Any]:
    text = transcript.strip()
    action_items: list[dict[str, str]] = []
    for line in text.splitlines():
        lower = line.lower()
        if any(k in lower for k in ("action item", "todo", "will ", "should ", "needs to")):
            action_items.append({"owner": "Unassigned", "task": line.strip()[:240]})
    return {
        "summary": text[:2000] if text else f"No transcript for {title}.",
        "keyDecisions": [],
        "actionItems": action_items[:8],
        "followUps": [],
        "engine": "fallback",
    }


async def build_structured_summary(
    *,
    title: str,
    transcript: str,
) -> dict[str, Any]:
    if not transcript.strip():
        return _fallback_summary(title, transcript)
    if not settings.openai_configured():
        return _fallback_summary(title, transcript)

    client = AsyncOpenAI(api_key=settings.openai_api_key)
    response = await client.chat.completions.create(
        model="gpt-4o-mini",
        temperature=0.2,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SUMMARY_SYSTEM},
            {
                "role": "user",
                "content": f"Title: {title}\n\nTranscript:\n{transcript[:12000]}",
            },
        ],
    )
    raw = response.choices[0].message.content or "{}"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return _fallback_summary(title, transcript)
    data["engine"] = "openai"
    return data


def format_summary_markdown(title: str, structured: dict[str, Any]) -> str:
    lines = [f"# {title}", "", "## Summary", "", structured.get("summary") or "", ""]
    decisions = structured.get("keyDecisions") or []
    if decisions:
        lines.extend(["## Key decisions", ""])
        lines.extend(f"- {d}" for d in decisions)
        lines.append("")
    actions = structured.get("actionItems") or []
    if actions:
        lines.extend(["## Action items", ""])
        for item in actions:
            if isinstance(item, dict):
                owner = item.get("owner") or "Unassigned"
                task = item.get("task") or ""
                due = item.get("dueDate")
                suffix = f" (due {due})" if due else ""
                lines.append(f"- **{owner}**: {task}{suffix}")
            else:
                lines.append(f"- {item}")
        lines.append("")
    follow = structured.get("followUps") or []
    if follow:
        lines.extend(["## Follow-ups", ""])
        lines.extend(f"- {f}" for f in follow)
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def format_summary_email_html(title: str, structured: dict[str, Any]) -> str:
    def esc(s: str) -> str:
        return re.sub(r"[<>&]", lambda m: {"<": "&lt;", ">": "&gt;", "&": "&amp;"}[m.group()], s)

    parts = [
        f"<h2>{esc(title)}</h2>",
        f"<h3>Summary</h3><p>{esc(structured.get('summary') or '')}</p>",
    ]
    actions = structured.get("actionItems") or []
    if actions:
        parts.append("<h3>Action items</h3><ul>")
        for item in actions:
            if isinstance(item, dict):
                owner = esc(str(item.get("owner") or "Unassigned"))
                task = esc(str(item.get("task") or ""))
                due = item.get("dueDate")
                due_s = f" <em>(due {esc(str(due))})</em>" if due else ""
                parts.append(f"<li><strong>{owner}</strong>: {task}{due_s}</li>")
            else:
                parts.append(f"<li>{esc(str(item))}</li>")
        parts.append("</ul>")
    decisions = structured.get("keyDecisions") or []
    if decisions:
        parts.append("<h3>Key decisions</h3><ul>")
        for d in decisions:
            parts.append(f"<li>{esc(str(d))}</li>")
        parts.append("</ul>")
    return "".join(parts)
