"""The decision: should the plugs be on right now?

Everything here is pure (no network, no files) so it's easy to test.

The idea is one remembered timestamp, `on_until`:
  * Every run, look at the forecast hours between now and `lead_minutes` from now.
  * If any of them is freezing AND likely wet, push `on_until` out to
    the end of that hour + `tail_hours`.
  * Plugs are on whenever now < on_until.

Because each run keeps pushing `on_until` forward while the storm is
going, the 8-hour tail automatically starts after the *last* stormy hour.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from freeze_guard.config import Rules
from freeze_guard.forecast import Hour


def is_stormy(hour: Hour, rules: Rules) -> bool:
    """Freezing (or close to it) and a decent chance of precipitation."""
    return hour.temp_f <= rules.max_temp_f and hour.precip_chance >= rules.min_precip_chance


def hours_in_window(hours: list[Hour], now: datetime, rules: Rules) -> list[Hour]:
    """Forecast hours that overlap [now, now + lead_minutes]."""
    window_end = now + timedelta(minutes=rules.lead_minutes)
    return [h for h in hours if h.start <= window_end and h.end > now]


def update_on_until(
    on_until: datetime | None, hours: list[Hour], now: datetime, rules: Rules
) -> datetime | None:
    """Return the new on_until after looking at the latest forecast."""
    stormy = [h for h in hours_in_window(hours, now, rules) if is_stormy(h, rules)]
    if not stormy:
        return on_until  # nothing new; keep whatever tail is already running
    candidate = max(h.end for h in stormy) + timedelta(hours=rules.tail_hours)
    if on_until is None or candidate > on_until:
        return candidate
    return on_until


def desired_state(
    mode: str, on_until: datetime | None, now: datetime, forecast_ok: bool
) -> bool | None:
    """True = on, False = off, None = leave the plugs alone.

    None only happens when the forecast failed and we aren't already in an
    on-window: we don't know if a storm is coming, so we don't turn things off.
    """
    if mode == "on":
        return True
    if mode == "off":
        return False
    if on_until is not None and now < on_until:
        return True
    return False if forecast_ok else None
