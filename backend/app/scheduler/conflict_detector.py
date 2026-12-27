from datetime import datetime
from typing import Dict, List, Optional

from app.scheduler.models import ScheduleBlock, ScheduleConflict


def _overlaps(a: ScheduleBlock, b: ScheduleBlock) -> bool:
    return a.start_utc < b.end_utc and b.start_utc < a.end_utc


def detect_conflicts(
    items: List[ScheduleBlock],
    day_start_utc: Optional[datetime] = None,
    day_end_utc: Optional[datetime] = None,
    deadlines_by_task_id: Optional[Dict[str, datetime]] = None,
) -> List[ScheduleConflict]:
    """Detect overlaps, availability violations, deadline violations, and invalid ranges."""
    conflicts: List[ScheduleConflict] = []
    deadlines = deadlines_by_task_id or {}

    for item in items:
        if item.end_utc <= item.start_utc:
            conflicts.append(
                ScheduleConflict(
                    conflict_type="invalid_time_range",
                    severity="error",
                    message=f"'{item.title}' has an invalid time range (end must be after start).",
                    item_titles=[item.title],
                )
            )

        if day_start_utc and day_end_utc and item.item_type not in ("routine", "completed"):
            if item.start_utc < day_start_utc or item.end_utc > day_end_utc:
                conflicts.append(
                    ScheduleConflict(
                        conflict_type="outside_availability",
                        severity="warning",
                        message=f"'{item.title}' is outside configured wake-up/sleep hours.",
                        item_titles=[item.title],
                    )
                )

        if item.task_id and item.task_id in deadlines and item.item_type == "task":
            dl = deadlines[item.task_id]
            if item.end_utc > dl:
                conflicts.append(
                    ScheduleConflict(
                        conflict_type="exceeds_deadline",
                        severity="warning",
                        message=f"'{item.title}' ends after its deadline.",
                        item_titles=[item.title],
                    )
                )

    ordered = sorted(items, key=lambda b: (b.start_utc, b.end_utc))
    for i in range(len(ordered)):
        a = ordered[i]
        for j in range(i + 1, len(ordered)):
            b = ordered[j]
            if b.start_utc >= a.end_utc:
                break
            if not _overlaps(a, b):
                continue

            types = {a.item_type, b.item_type}
            if "appointment" in types:
                c_type = "overlap_appointment"
                msg = f"'{a.title}' overlaps fixed appointment '{b.title}'."
            elif "routine" in types:
                c_type = "overlap_routine"
                msg = f"'{a.title}' overlaps routine '{b.title}'."
            else:
                c_type = "overlap_tasks"
                msg = f"'{a.title}' overlaps '{b.title}'."

            conflicts.append(
                ScheduleConflict(
                    conflict_type=c_type,
                    severity="error",
                    message=msg,
                    item_titles=[a.title, b.title],
                )
            )

    return conflicts
