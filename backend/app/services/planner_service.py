from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.database.collections import (
    GOALS_COLLECTION,
    ROUTINES_COLLECTION,
    SCHEDULE_ITEMS_COLLECTION,
    SCHEDULES_COLLECTION,
    TASKS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
)
from app.scheduler.availability import get_day_bounds_utc
from app.scheduler.conflict_detector import detect_conflicts
from app.scheduler.engine import generate_daily_schedule
from app.scheduler.models import CandidateTask, ScheduleBlock
from app.schemas.planner import (
    ApproveScheduleRequest,
    ConflictSchema,
    PlannerGenerateRequest,
    ScheduleHistoryEntry,
    ScheduleItemSchema,
    ScheduleResponse,
    UnscheduledItemSchema,
    ValidateScheduleRequest,
    ValidateScheduleResponse,
    WeeklyScheduleResponse,
)
from app.utils.exceptions import AppError, NotFoundError
from app.utils.time_utils import to_utc_iso, utc_now


def _parse_utc(dt_value: Any) -> Optional[datetime]:
    if dt_value is None:
        return None
    if isinstance(dt_value, datetime):
        if dt_value.tzinfo is None:
            return dt_value.replace(tzinfo=timezone.utc)
        return dt_value.astimezone(timezone.utc)
    if isinstance(dt_value, str):
        parsed = datetime.fromisoformat(dt_value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def _get_user_prefs(db: Any, current_user: Dict[str, Any]) -> Dict[str, Any]:
    pref = db[USER_PREFERENCES_COLLECTION].find_one({"user_id": current_user["_id"]})
    if pref:
        return pref
    return {
        "timezone": current_user.get("timezone", "UTC"),
        "wake_up_time": "07:00",
        "sleep_time": "23:00",
        "daily_work_hours": 8.0,
        "preferred_break_duration_minutes": 15,
    }


def generate_schedule_preview(
    db: Any,
    current_user: Dict[str, Any],
    payload: PlannerGenerateRequest,
    extra_candidates: Optional[List[CandidateTask]] = None,
) -> ScheduleResponse:
    """Generate a deterministic preview schedule without persisting to MongoDB."""
    user_id = current_user["_id"]
    prefs = _get_user_prefs(db, current_user)

    tz_name = prefs.get("timezone", "UTC")
    wake_up = payload.override_wake_up_time or prefs.get("wake_up_time", "07:00")
    sleep = payload.override_sleep_time or prefs.get("sleep_time", "23:00")
    work_hours = (
        payload.override_daily_work_hours
        if payload.override_daily_work_hours is not None
        else float(prefs.get("daily_work_hours", 8.0))
    )
    break_mins = (
        payload.override_break_minutes
        if payload.override_break_minutes is not None
        else int(prefs.get("preferred_break_duration_minutes", 15))
    )

    task_docs = list(db[TASKS_COLLECTION].find({"user_id": user_id}))
    routine_docs = list(db[ROUTINES_COLLECTION].find({"user_id": user_id}))
    goal_docs = list(db[GOALS_COLLECTION].find({"user_id": user_id}))
    active_goal_cats = {
        g.get("category", "")
        for g in goal_docs
        if g.get("status", "Active") == "Active" and g.get("category")
    }

    candidates = [
        CandidateTask(
            task_id=str(doc["_id"]),
            title=doc["title"],
            category=doc.get("category", "Personal"),
            priority=doc.get("priority", "Medium"),
            status=doc.get("status", "Pending"),
            estimated_duration_minutes=int(doc.get("estimated_duration_minutes", 60)),
            deadline=_parse_utc(doc.get("deadline")),
            start_time=_parse_utc(doc.get("start_time")),
            is_fixed=bool(doc.get("is_fixed", False)),
            postpone_count=int(doc.get("postpone_count", 0)),
        )
        for doc in task_docs
    ]
    if extra_candidates:
        candidates.extend(extra_candidates)

    result = generate_daily_schedule(
        target_date=payload.schedule_date,
        tasks=candidates,
        routines=routine_docs,
        tz_name=tz_name,
        wake_up_time=wake_up,
        sleep_time=sleep,
        daily_work_hours=work_hours,
        preferred_break_duration_minutes=break_mins,
        active_goal_categories=active_goal_cats,
    )

    return ScheduleResponse(
        schedule_date=result.schedule_date,
        timezone=result.timezone,
        status="preview",
        feasible=result.feasible,
        total_scheduled_minutes=result.total_scheduled_minutes,
        total_break_minutes=result.total_break_minutes,
        available_minutes=result.available_minutes,
        items=[
            ScheduleItemSchema(
                item_type=i.item_type,
                title=i.title,
                start_utc=to_utc_iso(i.start_utc) or "",
                end_utc=to_utc_iso(i.end_utc) or "",
                task_id=i.task_id,
                category=i.category,
                priority=i.priority,
                locked=i.locked,
                explanation=i.explanation,
            )
            for i in result.items
        ],
        unscheduled=[
            UnscheduledItemSchema(
                task_id=u.task_id,
                title=u.title,
                category=u.category,
                priority=u.priority,
                estimated_duration_minutes=u.estimated_duration_minutes,
                priority_score=u.priority_score,
                reason=u.reason,
            )
            for u in result.unscheduled
        ],
        conflicts=[
            ConflictSchema(
                conflict_type=c.conflict_type,
                severity=c.severity,
                message=c.message,
                item_titles=c.item_titles,
            )
            for c in result.conflicts
        ],
        summary=result.summary,
        created_at=to_utc_iso(utc_now()),
    )


def validate_schedule_items(
    db: Any,
    current_user: Dict[str, Any],
    payload: ValidateScheduleRequest,
) -> ValidateScheduleResponse:
    """Validate a proposed list of schedule items against availability and overlaps."""
    prefs = _get_user_prefs(db, current_user)
    day_start, day_end = get_day_bounds_utc(
        payload.schedule_date,
        prefs.get("wake_up_time", "07:00"),
        prefs.get("sleep_time", "23:00"),
        prefs.get("timezone", "UTC"),
    )

    blocks = [
        ScheduleBlock(
            item_type=i.item_type,
            title=i.title,
            start_utc=_parse_utc(i.start_utc) or day_start,
            end_utc=_parse_utc(i.end_utc) or day_start,
            task_id=i.task_id,
            category=i.category,
            priority=i.priority,
            locked=i.locked,
            explanation=i.explanation,
        )
        for i in payload.items
    ]
    conflicts = detect_conflicts(blocks, day_start_utc=day_start, day_end_utc=day_end)
    valid = not any(c.severity == "error" for c in conflicts)
    return ValidateScheduleResponse(
        valid=valid,
        conflicts=[
            ConflictSchema(
                conflict_type=c.conflict_type,
                severity=c.severity,
                message=c.message,
                item_titles=c.item_titles,
            )
            for c in conflicts
        ],
    )


def approve_and_save_schedule(
    db: Any,
    current_user: Dict[str, Any],
    payload: ApproveScheduleRequest,
) -> ScheduleResponse:
    """Validate and save an approved schedule as a new version, archiving prior versions."""
    validation = validate_schedule_items(
        db=db,
        current_user=current_user,
        payload=ValidateScheduleRequest(
            schedule_date=payload.schedule_date,
            items=payload.items,
        ),
    )
    if not validation.valid:
        raise AppError(
            "Cannot approve schedule containing error conflicts.",
            status_code=422,
            error_code="schedule_conflict",
            details={"conflicts": [c.model_dump() for c in validation.conflicts]},
        )

    user_id = current_user["_id"]
    date_str = payload.schedule_date.isoformat()
    sched_col = db[SCHEDULES_COLLECTION]
    items_col = db[SCHEDULE_ITEMS_COLLECTION]

    existing = list(sched_col.find({"user_id": user_id, "schedule_date": date_str}))
    next_version = max((int(d.get("version", 0)) for d in existing), default=0) + 1

    # Archive previous approved schedules for this date (preserve history)
    now = utc_now()
    for doc in existing:
        if doc.get("status") == "approved":
            sched_col.update_one(
                {"_id": doc["_id"], "user_id": user_id},
                {"$set": {"status": "archived", "updated_at": now}},
            )

    sched_doc = {
        "user_id": user_id,
        "schedule_date": date_str,
        "timezone": payload.timezone,
        "version": next_version,
        "status": "approved",
        "feasible": payload.feasible,
        "total_scheduled_minutes": payload.total_scheduled_minutes,
        "total_break_minutes": payload.total_break_minutes,
        "available_minutes": payload.available_minutes,
        "unscheduled": [u.model_dump() for u in payload.unscheduled],
        "conflicts": [c.model_dump() for c in validation.conflicts],
        "summary": payload.summary,
        "created_at": now,
        "approved_at": now,
        "updated_at": now,
    }
    res = sched_col.insert_one(sched_doc)
    schedule_id = res.inserted_id

    item_docs = [
        {
            "user_id": user_id,
            "schedule_id": schedule_id,
            "schedule_date": date_str,
            "item_type": i.item_type,
            "title": i.title,
            "start_utc": _parse_utc(i.start_utc),
            "end_utc": _parse_utc(i.end_utc),
            "task_id": i.task_id,
            "category": i.category,
            "priority": i.priority,
            "locked": i.locked,
            "explanation": i.explanation,
            "created_at": now,
        }
        for i in payload.items
    ]
    if item_docs:
        items_col.insert_many(item_docs)

    return ScheduleResponse(
        id=str(schedule_id),
        schedule_date=date_str,
        timezone=payload.timezone,
        version=next_version,
        status="approved",
        feasible=payload.feasible,
        total_scheduled_minutes=payload.total_scheduled_minutes,
        total_break_minutes=payload.total_break_minutes,
        available_minutes=payload.available_minutes,
        items=payload.items,
        unscheduled=payload.unscheduled,
        conflicts=validation.conflicts,
        summary=payload.summary,
        created_at=to_utc_iso(now),
        approved_at=to_utc_iso(now),
    )


def _load_schedule_response(db: Any, sched_doc: Dict[str, Any]) -> ScheduleResponse:
    item_docs = list(
        db[SCHEDULE_ITEMS_COLLECTION].find(
            {"user_id": sched_doc["user_id"], "schedule_id": sched_doc["_id"]}
        )
    )
    item_docs.sort(key=lambda d: d.get("start_utc") or datetime.min.replace(tzinfo=timezone.utc))

    return ScheduleResponse(
        id=str(sched_doc["_id"]),
        schedule_date=sched_doc["schedule_date"],
        timezone=sched_doc.get("timezone", "UTC"),
        version=int(sched_doc.get("version", 1)),
        status=sched_doc.get("status", "approved"),
        feasible=bool(sched_doc.get("feasible", True)),
        total_scheduled_minutes=int(sched_doc.get("total_scheduled_minutes", 0)),
        total_break_minutes=int(sched_doc.get("total_break_minutes", 0)),
        available_minutes=int(sched_doc.get("available_minutes", 0)),
        items=[
            ScheduleItemSchema(
                item_type=i.get("item_type", "task"),
                title=i["title"],
                start_utc=to_utc_iso(i.get("start_utc")) or "",
                end_utc=to_utc_iso(i.get("end_utc")) or "",
                task_id=i.get("task_id"),
                category=i.get("category", "General"),
                priority=i.get("priority"),
                locked=bool(i.get("locked", False)),
                explanation=i.get("explanation", ""),
            )
            for i in item_docs
        ],
        unscheduled=[UnscheduledItemSchema(**u) for u in sched_doc.get("unscheduled", [])],
        conflicts=[ConflictSchema(**c) for c in sched_doc.get("conflicts", [])],
        summary=sched_doc.get("summary", {}),
        created_at=to_utc_iso(sched_doc.get("created_at")),
        approved_at=to_utc_iso(sched_doc.get("approved_at")),
    )


def get_daily_schedule(
    db: Any,
    user_id: Any,
    schedule_date: date,
    version: Optional[int] = None,
) -> Optional[ScheduleResponse]:
    date_str = schedule_date.isoformat()
    docs = list(db[SCHEDULES_COLLECTION].find({"user_id": user_id, "schedule_date": date_str}))
    if not docs:
        return None
    if version is not None:
        match = next((d for d in docs if int(d.get("version", 0)) == version), None)
        if match is None:
            raise NotFoundError(f"Schedule version {version} not found for {date_str}.")
        return _load_schedule_response(db, match)

    approved = [d for d in docs if d.get("status") == "approved"]
    chosen = max(approved or docs, key=lambda d: int(d.get("version", 0)))
    return _load_schedule_response(db, chosen)


def get_weekly_schedule(
    db: Any,
    user_id: Any,
    start_date: date,
) -> WeeklyScheduleResponse:
    days: List[ScheduleResponse] = []
    for offset in range(7):
        d = start_date + timedelta(days=offset)
        sched = get_daily_schedule(db, user_id, d)
        if sched is not None:
            days.append(sched)
    return WeeklyScheduleResponse(
        start_date=start_date.isoformat(),
        end_date=(start_date + timedelta(days=6)).isoformat(),
        days=days,
    )


def get_schedule_history(
    db: Any,
    user_id: Any,
    schedule_date: date,
) -> List[ScheduleHistoryEntry]:
    docs = list(
        db[SCHEDULES_COLLECTION].find(
            {"user_id": user_id, "schedule_date": schedule_date.isoformat()}
        )
    )
    docs.sort(key=lambda d: int(d.get("version", 0)), reverse=True)
    return [
        ScheduleHistoryEntry(
            id=str(d["_id"]),
            schedule_date=d["schedule_date"],
            version=int(d.get("version", 1)),
            status=d.get("status", "approved"),
            feasible=bool(d.get("feasible", True)),
            total_scheduled_minutes=int(d.get("total_scheduled_minutes", 0)),
            created_at=to_utc_iso(d.get("created_at")) or "",
            approved_at=to_utc_iso(d.get("approved_at")),
        )
        for d in docs
    ]
