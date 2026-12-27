from datetime import date, datetime, time, timezone
from typing import List, Tuple
from zoneinfo import ZoneInfo

from app.scheduler.models import Interval


def parse_hhmm(value: str) -> time:
    hh, mm = value.split(":")
    return time(hour=int(hh), minute=int(mm))


def get_day_bounds_utc(
    target_date: date,
    wake_up_hhmm: str,
    sleep_hhmm: str,
    tz_name: str,
) -> Tuple[datetime, datetime]:
    """Convert local wake/sleep times on target_date into timezone-aware UTC datetimes."""
    tz = ZoneInfo(tz_name)
    wake_t = parse_hhmm(wake_up_hhmm)
    sleep_t = parse_hhmm(sleep_hhmm)

    start_local = datetime.combine(target_date, wake_t, tzinfo=tz)
    end_local = datetime.combine(target_date, sleep_t, tzinfo=tz)
    if end_local <= start_local:
        # Handle schedules that end after midnight
        from datetime import timedelta

        end_local += timedelta(days=1)

    return start_local.astimezone(timezone.utc), end_local.astimezone(timezone.utc)


def merge_intervals(intervals: List[Interval]) -> List[Interval]:
    """Merge overlapping or adjacent busy intervals."""
    valid = [iv for iv in intervals if iv.end > iv.start]
    if not valid:
        return []
    ordered = sorted(valid, key=lambda iv: (iv.start, iv.end))
    merged: List[Interval] = [Interval(ordered[0].start, ordered[0].end)]
    for iv in ordered[1:]:
        last = merged[-1]
        if iv.start <= last.end:
            if iv.end > last.end:
                last.end = iv.end
        else:
            merged.append(Interval(iv.start, iv.end))
    return merged


def subtract_intervals(window: Interval, busy: List[Interval]) -> List[Interval]:
    """Return free intervals inside window after removing all busy blocks."""
    merged_busy = merge_intervals(busy)
    free: List[Interval] = []
    cursor = window.start

    for block in merged_busy:
        if block.end <= window.start or block.start >= window.end:
            continue
        b_start = max(block.start, window.start)
        b_end = min(block.end, window.end)
        if b_start > cursor:
            free.append(Interval(cursor, b_start))
        cursor = max(cursor, b_end)

    if cursor < window.end:
        free.append(Interval(cursor, window.end))

    return free
