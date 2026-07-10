from app.services.bot_lifecycle import map_recall_status_code, normalize_status
from app.services.meeting_summary import format_summary_markdown, _fallback_summary


def test_normalize_bot_status():
    assert normalize_status("done") == "completed"
    assert normalize_status("in_meeting") == "connected"
    assert normalize_status("processing") == "summarizing"


def test_map_recall_waiting_room():
    from app.db.models import BotSessionStatus

    assert map_recall_status_code("in_waiting_room") == BotSessionStatus.waiting_admission


def test_structured_summary_fallback():
    data = _fallback_summary("Demo", "Action item: ship bots")
    md = format_summary_markdown("Demo", data)
    assert "Demo" in md
    assert "Action items" in md or "ship" in md.lower()
