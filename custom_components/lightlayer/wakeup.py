"""Pure wake-up schedule and interpolation helpers.

Do not infer an alarm from arbitrary events: use a verified next-alarm
sensor or input_datetime with an explicit timestamp.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from math import pow
from zoneinfo import ZoneInfo


def parse_alarm(value: object, *, timezone_name: str = 'UTC') -> datetime | None:
    """Return an aware UTC datetime, or None for unknown/invalid alarm states.

    ISO8601 is preferred. Local input_datetime states are interpreted in the
    Home Assistant configured timezone. Epoch milliseconds are also accepted.
    """
    if value is None or str(value).strip().lower() in (
        '', 'unknown', 'unavailable', 'none', 'null', 'off', 'on'
    ):
        return None
    try:
        raw = str(value).strip()
        if raw.replace('.', '', 1).isdigit():
            timestamp = float(raw)
            if timestamp > 10**11:
                timestamp /= 1000
            result = datetime.fromtimestamp(timestamp, timezone.utc)
        else:
            result = datetime.fromisoformat(raw.replace('Z', '+00:00'))
            if result.tzinfo is None:
                result = result.replace(tzinfo=ZoneInfo(timezone_name))
        if result.year < 2000 or result.year > 2100:
            return None
        return result.astimezone(timezone.utc)
    except (ValueError, OverflowError, TypeError, OSError, KeyError):
        return None


def alarm_start(alarm: datetime, minutes: int) -> datetime:
    return alarm - timedelta(minutes=minutes)


def should_schedule(now: datetime, start: datetime, alarm: datetime) -> bool:
    """Do not wake the room if HA restarted after the planned start."""
    return now < start < alarm


def sunrise_progress(now: datetime, start: datetime, alarm: datetime, curve: str = 'ease_in') -> float:
    duration = (alarm - start).total_seconds()
    if duration <= 0:
        return 1.0
    linear = max(0.0, min(1.0, (now - start).total_seconds() / duration))
    return pow(linear, 1.5) if curve == 'ease_in' else linear


def sunrise_values(progress: float, start_b: int, end_b: int,
                   start_kelvin: int, end_kelvin: int) -> tuple[int, int]:
    progress = max(0, min(1, progress))
    brightness = round(start_b + (end_b - start_b) * progress)
    kelvin = round(start_kelvin + (end_kelvin - start_kelvin) * progress)
    return max(1, min(100, brightness)), max(1800, min(10000, kelvin))
