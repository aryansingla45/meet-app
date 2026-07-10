from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from app.services.mfa import generate_totp_secret, verify_totp, _hotp
from app.services.propose import _in_dnd
from app.services.recurrence import expand_event_occurrences
from app.db.models import SchedulingPreferences


def test_totp_roundtrip():
    secret = generate_totp_secret()
    counter = int(datetime.now(timezone.utc).timestamp()) // 30
    code = _hotp(secret, counter)
    assert verify_totp(secret, code)


def test_dnd_overnight():
    pref = SchedulingPreferences(
        user_id=__import__("uuid").uuid4(),
        do_not_disturb_hours=[{"start": "22:00", "end": "07:00"}],
    )
    start = datetime(2026, 7, 11, 23, 0, tzinfo=timezone.utc)
    end = start + timedelta(minutes=30)
    assert _in_dnd(pref, start, end) is True
    day = datetime(2026, 7, 11, 10, 0, tzinfo=timezone.utc)
    assert _in_dnd(pref, day, day + timedelta(minutes=30)) is False


def test_expand_weekly_rrule():
    start = datetime(2026, 7, 6, 15, 0, tzinfo=timezone.utc)  # Monday
    end = start + timedelta(hours=1)
    event = SimpleNamespace(
        start_time=start,
        end_time=end,
        rrule="RRULE:FREQ=WEEKLY;INTERVAL=1",
    )
    window_start = datetime(2026, 7, 13, 0, 0, tzinfo=timezone.utc)
    window_end = datetime(2026, 7, 14, 0, 0, tzinfo=timezone.utc)
    occ = expand_event_occurrences(event, window_start, window_end)
    assert len(occ) >= 1
    assert occ[0][0].day == 13
