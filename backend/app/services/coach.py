"""Live sales-coach helpers: question detection and speaker roles."""

from __future__ import annotations

import re
from typing import Any

QUESTION_PREFIX = re.compile(
    r"^(who|what|when|where|why|how|can|could|would|will|do|does|did|is|are|"
    r"am|have|has|should|may|might|tell me|explain|clarify)\b",
    re.IGNORECASE,
)


def looks_like_question(text: str) -> bool:
    t = (text or "").strip()
    if len(t) < 8:
        return False
    if "?" in t:
        return True
    return bool(QUESTION_PREFIX.search(t))


def majority_speaker(words: list[dict[str, Any]] | None) -> int | None:
    if not words:
        return None
    counts: dict[int, int] = {}
    for w in words:
        sp = w.get("speaker")
        if sp is None:
            continue
        try:
            sid = int(sp)
        except (TypeError, ValueError):
            continue
        counts[sid] = counts.get(sid, 0) + 1
    if not counts:
        return None
    return max(counts, key=counts.get)


def should_coach_for_speaker(
    speaker: int | None,
    *,
    self_speakers: set[int],
    coach_all: bool,
) -> bool:
    """Suggest answers for client speakers (everyone except labeled self)."""
    if coach_all or speaker is None:
        return True
    if not self_speakers:
        # No self labeled yet — coach on all questions (safer for demos)
        return True
    return speaker not in self_speakers
