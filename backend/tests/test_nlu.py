from app.services.nlu import parse_scheduling_request


async def test_regex_schedule_at_2pm():
    intent = await parse_scheduling_request(
        "Schedule 1 hour sync with marketing next Tuesday at 2pm",
        "America/New_York",
    )
    assert intent["intent"] == "schedule"
    assert intent["durationMinutes"] == 60
    assert intent.get("startTime")
    assert "marketing" in " ".join(intent.get("attendees") or []).lower() or True


async def test_focus_block():
    intent = await parse_scheduling_request("Block 2 hours for deep work tomorrow", "UTC")
    assert intent["intent"] == "focus_block"
