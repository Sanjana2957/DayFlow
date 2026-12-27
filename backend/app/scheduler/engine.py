from datetime import date, datetime, timedelta, timezone
from typing import Dict, List, Optional, Set

from app.scheduler.availability import get_day_bounds_utc, parse_hhmm, subtract_intervals
from app.scheduler.conflict_detector import detect_conflicts
from app.scheduler.models import (
    CandidateTask,
    Interval,
    ScheduleBlock,
    ScheduleResult,
    UnscheduledItem,
)
from app.scheduler.prioritizer import score_and_sort_tasks
from zoneinfo import ZoneInfo

WEEKDAY_ABBR = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def _build_routine_blocks(
    routines: List[dict],
    target_date: date,
    tz_name: str,
) -> List[ScheduleBlock]:
    day_abbr = WEEKDAY_ABBR[target_date.weekday()]
    tz = ZoneInfo(tz_name)
    blocks: List[ScheduleBlock] = []
    for r in routines:
        if not r.get("is_active", True):
            continue
        if day_abbr not in r.get("recurrence_days", []):
            continue
        start_local = datetime.combine(target_date, parse_hhmm(r["start_time"]), tzinfo=tz)
        end_local = datetime.combine(target_date, parse_hhmm(r["end_time"]), tzinfo=tz)
        if end_local <= start_local:
            continue
        blocks.append(
            ScheduleBlock(
                item_type="routine",
                title=r["name"],
                start_utc=start_local.astimezone(timezone.utc),
                end_utc=end_local.astimezone(timezone.utc),
                category=r.get("category", "Personal"),
                locked=True,
                explanation=f"Fixed daily routine ({r['start_time']}–{r['end_time']}).",
            )
        )
    return blocks


def generate_daily_schedule(
    target_date: date,
    tasks: List[CandidateTask],
    routines: List[dict],
    tz_name: str = "UTC",
    wake_up_time: str = "07:00",
    sleep_time: str = "23:00",
    daily_work_hours: float = 8.0,
    preferred_break_duration_minutes: int = 15,
    active_goal_categories: Optional[Set[str]] = None,
    reference_now: Optional[datetime] = None,
) -> ScheduleResult:
    """Deterministically generate a conflict-free daily schedule preview."""
    now = reference_now or datetime.now(timezone.utc)
    day_start_utc, day_end_utc = get_day_bounds_utc(target_date, wake_up_time, sleep_time, tz_name)
    day_window = Interval(day_start_utc, day_end_utc)
    tz = ZoneInfo(tz_name)

    locked_blocks: List[ScheduleBlock] = []
    deadlines_by_id: Dict[str, datetime] = {}

    # 1. Active routines are locked commitments
    locked_blocks.extend(_build_routine_blocks(routines, target_date, tz_name))

    # 2. Separate fixed commitments, completed tasks, and schedulable candidate tasks
    schedulable: List[CandidateTask] = []
    for task in tasks:
        if task.deadline is not None:
            deadlines_by_id[task.task_id] = task.deadline

        if task.status == "Completed":
            # Never reschedule completed tasks; preserve if they occurred/started on target_date
            if task.start_time is not None:
                local_day = task.start_time.astimezone(tz).date()
                if local_day == target_date:
                    end_utc = task.start_time + timedelta(minutes=task.estimated_duration_minutes)
                    locked_blocks.append(
                        ScheduleBlock(
                            item_type="completed",
                            title=task.title,
                            start_utc=task.start_time,
                            end_utc=end_utc,
                            task_id=task.task_id,
                            category=task.category,
                            priority=task.priority,
                            locked=True,
                            explanation="Completed task preserved in history (not rescheduled).",
                        )
                    )
            continue

        if task.is_fixed and task.start_time is not None:
            local_day = task.start_time.astimezone(tz).date()
            if local_day == target_date:
                end_utc = task.start_time + timedelta(minutes=task.estimated_duration_minutes)
                locked_blocks.append(
                    ScheduleBlock(
                        item_type="appointment",
                        title=task.title,
                        start_utc=task.start_time,
                        end_utc=end_utc,
                        task_id=task.task_id,
                        category=task.category,
                        priority=task.priority,
                        locked=True,
                        explanation="Fixed commitment protected from automatic rescheduling.",
                    )
                )
            continue

        schedulable.append(task)

    # 3. Calculate available free intervals after removing locked blocks
    busy_intervals = [Interval(b.start_utc, b.end_utc) for b in locked_blocks]
    free_intervals = subtract_intervals(day_window, busy_intervals)
    raw_available_minutes = sum(iv.duration_minutes for iv in free_intervals)
    max_task_minutes = int(min(raw_available_minutes, max(daily_work_hours, 0.5) * 60))

    # 4. Prioritization
    prioritized = score_and_sort_tasks(
        schedulable,
        reference_now=now,
        active_goal_categories=active_goal_categories,
    )

    # 5. Deterministic first-fit slot allocation with adaptive breaks
    scheduled_items: List[ScheduleBlock] = list(locked_blocks)
    unscheduled: List[UnscheduledItem] = []
    allocated_task_minutes = 0
    total_break_minutes = 0
    continuous_focus = 0
    working_free = [Interval(iv.start, iv.end) for iv in free_intervals]

    short_break = max(5, min(preferred_break_duration_minutes, 60))
    long_break = min(max(short_break * 2, 20), 60)

    for idx_task, task in enumerate(prioritized):
        dur = max(5, int(task.estimated_duration_minutes))

        if allocated_task_minutes + dur > max_task_minutes:
            unscheduled.append(
                UnscheduledItem(
                    task_id=task.task_id,
                    title=task.title,
                    category=task.category,
                    priority=task.priority,
                    estimated_duration_minutes=dur,
                    priority_score=task.priority_score,
                    reason=(
                        f"Exceeds daily available work limit ({daily_work_hours}h). "
                        "Consider postponing or increasing daily hours."
                    ),
                )
            )
            continue

        placed = False
        for idx, slot in enumerate(working_free):
            if slot.duration_minutes < dur:
                continue

            start_dt = slot.start
            end_dt = start_dt + timedelta(minutes=dur)
            scheduled_items.append(
                ScheduleBlock(
                    item_type="task",
                    title=task.title,
                    start_utc=start_dt,
                    end_utc=end_dt,
                    task_id=task.task_id,
                    category=task.category,
                    priority=task.priority,
                    locked=False,
                    explanation=f"Scheduled ({task.priority_explanation}).",
                )
            )
            allocated_task_minutes += dur
            continuous_focus += dur
            slot.start = end_dt
            placed = True

            # Insert a break after substantial focus if enough room remains in the slot
            break_needed = 0
            break_label = "Short Break"
            if continuous_focus >= 150:
                break_needed = long_break
                break_label = "Long Break"
                continuous_focus = 0
            elif dur >= 50 or continuous_focus >= 90:
                break_needed = short_break
                continuous_focus = 0

            next_dur = (
                int(prioritized[idx_task + 1].estimated_duration_minutes)
                if idx_task + 1 < len(prioritized)
                else 0
            )
            min_room_after_break = max(10, next_dur) if next_dur > 0 and slot.duration_minutes >= next_dur else 10
            if break_needed > 0 and slot.duration_minutes >= break_needed + min_room_after_break:
                b_start = slot.start
                b_end = b_start + timedelta(minutes=break_needed)
                scheduled_items.append(
                    ScheduleBlock(
                        item_type="break",
                        title=break_label,
                        start_utc=b_start,
                        end_utc=b_end,
                        category="Health",
                        locked=False,
                        explanation=f"Recommended {break_needed}-minute recovery break.",
                    )
                )
                slot.start = b_end
                total_break_minutes += break_needed

            # Remove exhausted free interval
            if slot.duration_minutes <= 0:
                working_free.pop(idx)
            break

        if not placed:
            unscheduled.append(
                UnscheduledItem(
                    task_id=task.task_id,
                    title=task.title,
                    category=task.category,
                    priority=task.priority,
                    estimated_duration_minutes=dur,
                    priority_score=task.priority_score,
                    reason=(
                        f"No continuous {dur}-minute free slot available without overlapping "
                        "existing commitments or routines."
                    ),
                )
            )

    scheduled_items.sort(key=lambda b: (b.start_utc, b.end_utc))
    conflicts = detect_conflicts(
        scheduled_items,
        day_start_utc=day_start_utc,
        day_end_utc=day_end_utc,
        deadlines_by_task_id=deadlines_by_id,
    )
    has_error_conflict = any(c.severity == "error" for c in conflicts)

    return ScheduleResult(
        schedule_date=target_date.isoformat(),
        timezone=tz_name,
        items=scheduled_items,
        unscheduled=unscheduled,
        conflicts=conflicts,
        feasible=(not has_error_conflict and len(unscheduled) == 0),
        total_scheduled_minutes=allocated_task_minutes,
        total_break_minutes=total_break_minutes,
        available_minutes=max_task_minutes,
        summary={
            "scheduled_tasks": sum(1 for i in scheduled_items if i.item_type == "task"),
            "breaks": sum(1 for i in scheduled_items if i.item_type == "break"),
            "fixed_commitments": sum(
                1 for i in scheduled_items if i.item_type in ("appointment", "routine")
            ),
            "completed_preserved": sum(1 for i in scheduled_items if i.item_type == "completed"),
            "unscheduled_count": len(unscheduled),
            "conflict_count": len(conflicts),
        },
    )
