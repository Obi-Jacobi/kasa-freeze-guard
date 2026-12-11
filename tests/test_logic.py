from datetime import datetime, timedelta, timezone

import pytest

from freeze_guard.config import Rules
from freeze_guard.forecast import Hour
from freeze_guard.logic import desired_state, is_stormy, update_on_until

RULES = Rules(max_temp_f=33, min_precip_chance=40, lead_minutes=30, tail_hours=8)
T0 = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)


def hour(offset_h: int, temp: float, chance: int) -> Hour:
    start = T0 + timedelta(hours=offset_h)
    return Hour(start, start + timedelta(hours=1), temp, chance, "")


def at(h: int, m: int = 0) -> datetime:
    return T0 + timedelta(hours=h, minutes=m)


# A storm from hour 2 to hour 5 (four stormy hours), dry and cold after.
STORM = [hour(0, 36, 10), hour(1, 34, 20)] + [hour(i, 30, 70) for i in range(2, 6)] + [
    hour(i, 28, 5) for i in range(6, 20)
]


@pytest.mark.parametrize(
    "temp, chance, expected",
    [(32, 60, True), (33, 40, True), (34, 90, False), (20, 39, False)],
)
def test_is_stormy(temp, chance, expected):
    assert is_stormy(hour(0, temp, chance), RULES) is expected


def test_quiet_forecast_stays_off():
    hours = [hour(i, 25, 0) for i in range(12)]
    on_until = update_on_until(None, hours, at(0), RULES)
    assert on_until is None
    assert desired_state("auto", on_until, at(0), forecast_ok=True) is False


def test_warm_rain_does_not_trigger():
    hours = [hour(i, 40, 90) for i in range(12)]
    assert update_on_until(None, hours, at(0), RULES) is None


def test_turns_on_30_minutes_before_storm():
    # 1:20 -> storm at 2:00 is 40 min away: not yet.
    assert update_on_until(None, STORM, at(1, 20), RULES) is None
    # 1:30 -> storm is exactly 30 min away: on.
    on_until = update_on_until(None, STORM, at(1, 30), RULES)
    assert on_until == at(3) + timedelta(hours=8)
    assert desired_state("auto", on_until, at(1, 30), forecast_ok=True) is True


def test_tail_runs_8_hours_after_last_stormy_hour():
    # Simulate cron every 10 minutes through the whole storm and beyond.
    on_until = None
    states = {}
    t = at(0)
    while t < at(16):
        on_until = update_on_until(on_until, STORM, t, RULES)
        states[t] = desired_state("auto", on_until, t, forecast_ok=True)
        t += timedelta(minutes=10)

    last_stormy_hour_end = at(6)
    assert on_until == last_stormy_hour_end + timedelta(hours=8)
    assert states[at(1, 20)] is False
    assert states[at(1, 30)] is True
    assert states[at(13, 50)] is True  # still in the 8h tail
    assert states[at(14, 0)] is False  # tail over


def test_on_until_never_moves_backwards():
    later = at(20)
    assert update_on_until(later, STORM, at(1, 30), RULES) == later


def test_forecast_failure_keeps_running_window_on():
    assert desired_state("auto", at(5), at(4), forecast_ok=False) is True


def test_forecast_failure_outside_window_leaves_plugs_alone():
    assert desired_state("auto", None, at(4), forecast_ok=False) is None
    assert desired_state("auto", at(1), at(4), forecast_ok=False) is None


@pytest.mark.parametrize("mode, expected", [("on", True), ("off", False)])
def test_manual_modes_override(mode, expected):
    assert desired_state(mode, at(5), at(4), forecast_ok=True) is expected
    assert desired_state(mode, None, at(4), forecast_ok=False) is expected
