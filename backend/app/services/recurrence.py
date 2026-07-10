"""Recurrence helpers — expand RRULE occurrences for conflict checks."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

try:
    from dateutil.rrule import rrulestr
except ImportError:  # pragma: no cover
    rrulestr = None  # type: ignore


def expand_event_occurrences(
    event: Any,
    window_start: datetime,
    window_end: datetime,
    *,
    max_instances: int = 64,
) -> list[tuple[datetime, datetime]]:
    """Return (start, end) instances overlapping the window."""
    start = event.start_time
    end = event.end_time
    if start.tzinfo is None:
        start = start.replace(tzinfo=timezone.utc)
    if end.tzinfo is None:
        end = end.replace(tzinfo=timezone.utc)

    duration = end - start
    rrule_raw = (getattr(event, "rrule", None) or "").strip()
    if not rrule_raw or rrulestr is None:
        if start < window_end and end > window_start:
            return [(start, end)]
        return []

    # Google stores "RRULE:FREQ=WEEKLY" possibly multi-line with EXDATE
    lines = [ln.strip() for ln in rrule_raw.replace("\r", "").split("\n") if ln.strip()]
    rule_line = next((ln for ln in lines if ln.upper().startswith("RRULE")), lines[0])
    try:
        rule = rrulestr(rule_line, dtstart=start)
    except Exception:  # noqa: BLE001
        if start < window_end and end > window_start:
            return [(start, end)]
        return []

    instances: list[tuple[datetime, datetime]] = []
    # Look a bit before window so long events are caught
    scan_start = window_start - duration
    for occ in rule.between(scan_start, window_end, inc=True):
        if occ.tzinfo is None:
            occ = occ.replace(tzinfo=start.tzinfo or timezone.utc)
        occ_end = occ + duration
        if occ < window_end and occ_end > window_start:
            instances.append((occ, occ_end))
        if len(instances) >= max_instances:
            break
    return instances
