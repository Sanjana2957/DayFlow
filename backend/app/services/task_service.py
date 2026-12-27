import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from pymongo.errors import PyMongoError

from app.database.collections import TASKS_COLLECTION
from app.schemas.task import (
    TaskCreateRequest,
    TaskPostponeRequest,
    TaskResponse,
    TaskStatsResponse,
    TaskUpdateRequest,
)
from app.services import notification_service
from app.utils.exceptions import AppError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now

logger = logging.getLogger(__name__)

PRIORITY_RANK = {"Critical": 4, "High": 3, "Medium": 2, "Low": 1}


def _normalize_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _compute_effective_status(doc: Dict[str, Any]) -> str:
    raw_status = doc.get("status", "Pending")
    if raw_status == "Completed":
        return "Completed"
    deadline = _normalize_utc(doc.get("deadline"))
    if deadline is not None and deadline < utc_now():
        return "Overdue"
    return raw_status


def serialize_task(doc: Dict[str, Any]) -> TaskResponse:
    return TaskResponse(
        id=str(doc["_id"]),
        user_id=str(doc["user_id"]),
        title=doc["title"],
        description=doc.get("description", ""),
        category=doc.get("category", "Personal"),
        priority=doc.get("priority", "Medium"),
        status=_compute_effective_status(doc),
        deadline=to_utc_iso(doc.get("deadline")),
        start_time=to_utc_iso(doc.get("start_time")),
        estimated_duration_minutes=int(doc.get("estimated_duration_minutes", 60)),
        actual_duration_minutes=doc.get("actual_duration_minutes"),
        is_fixed=bool(doc.get("is_fixed", False)),
        postpone_count=int(doc.get("postpone_count", 0)),
        completed_at=to_utc_iso(doc.get("completed_at")),
        created_at=to_utc_iso(doc.get("created_at")) or "",
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def _get_owned_task(db: Any, user_id: Any, task_id: str) -> Dict[str, Any]:
    try:
        oid = parse_object_id(task_id)
    except ValueError as exc:
        raise AppError("Invalid task identifier.", status_code=400, error_code="invalid_id") from exc

    doc = db[TASKS_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Task not found.")
    return doc


def _record_task_activity(db: Any, user_id: Any, task: Dict[str, Any], action: str) -> None:
    try:
        notification_service.record_task_activity(db, user_id, task, action)
    except PyMongoError:
        logger.exception(
            "Task operation succeeded, but its notification could not be persisted.",
            extra={"task_id": str(task.get("_id", "")), "task_action": action},
        )


def _invalidate_task_reminders(db: Any, user_id: Any, task_id: Any) -> None:
    try:
        notification_service.invalidate_task_reminders(db, user_id, task_id)
    except PyMongoError:
        logger.exception(
            "Task operation succeeded, but stale reminders could not be invalidated.",
            extra={"task_id": str(task_id)},
        )


def _process_user_reminders(db: Any, user_id: Any) -> None:
    try:
        notification_service.generate_reminders(db, user_id)
    except PyMongoError:
        logger.exception(
            "Task operation succeeded, but reminder generation failed.",
            extra={"user_id": str(user_id)},
        )


def create_task(db: Any, user_id: Any, payload: TaskCreateRequest) -> TaskResponse:
    now = utc_now()
    deadline = _normalize_utc(payload.deadline)
    start_time = _normalize_utc(payload.start_time)

    if start_time and deadline and start_time > deadline:
        raise AppError(
            "Task start_time cannot be later than deadline.",
            status_code=422,
            error_code="invalid_date_range",
        )

    doc: Dict[str, Any] = {
        "user_id": user_id,
        "title": payload.title,
        "description": payload.description or "",
        "category": payload.category,
        "priority": payload.priority,
        "status": payload.status,
        "deadline": deadline,
        "start_time": start_time,
        "estimated_duration_minutes": payload.estimated_duration_minutes,
        "actual_duration_minutes": None,
        "is_fixed": payload.is_fixed,
        "postpone_count": 0,
        "completed_at": now if payload.status == "Completed" else None,
        "created_at": now,
        "updated_at": now,
    }
    res = db[TASKS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    _record_task_activity(db, user_id, doc, "created")
    _process_user_reminders(db, user_id)
    return serialize_task(doc)


def list_tasks(
    db: Any,
    user_id: Any,
    search: Optional[str] = None,
    category: Optional[str] = None,
    priority: Optional[str] = None,
    status: Optional[str] = None,
    sort_by: str = "created_at",
    sort_order: str = "desc",
) -> List[TaskResponse]:
    docs = list(db[TASKS_COLLECTION].find({"user_id": user_id}))
    items = [serialize_task(d) for d in docs]

    if search and search.strip():
        needle = search.strip().lower()
        items = [
            t
            for t in items
            if needle in t.title.lower()
            or needle in t.description.lower()
            or needle in t.category.lower()
        ]
    if category and category.strip():
        cat_lower = category.strip().lower()
        items = [t for t in items if t.category.lower() == cat_lower]
    if priority and priority.strip():
        pri_lower = priority.strip().lower()
        items = [t for t in items if t.priority.lower() == pri_lower]
    if status and status.strip():
        st_lower = status.strip().lower()
        items = [t for t in items if t.status.lower() == st_lower]

    reverse = sort_order.lower() != "asc"
    if sort_by == "priority":
        items.sort(key=lambda t: PRIORITY_RANK.get(t.priority, 0), reverse=reverse)
    elif sort_by == "deadline":
        # Push tasks without deadlines to the end regardless of sort direction
        items.sort(key=lambda t: (t.deadline is None, t.deadline or ""), reverse=False)
        if reverse:
            with_dl = [t for t in items if t.deadline]
            without_dl = [t for t in items if not t.deadline]
            with_dl.reverse()
            items = with_dl + without_dl
    elif sort_by == "title":
        items.sort(key=lambda t: t.title.lower(), reverse=reverse)
    else:
        items.sort(key=lambda t: t.created_at or "", reverse=reverse)

    return items


def get_task(db: Any, user_id: Any, task_id: str) -> TaskResponse:
    return serialize_task(_get_owned_task(db, user_id, task_id))


def update_task(db: Any, user_id: Any, task_id: str, payload: TaskUpdateRequest) -> TaskResponse:
    existing = _get_owned_task(db, user_id, task_id)
    updates: Dict[str, Any] = {}
    fields = payload.model_dump(exclude_unset=True)

    for key in (
        "title",
        "description",
        "category",
        "priority",
        "status",
        "estimated_duration_minutes",
        "actual_duration_minutes",
        "is_fixed",
    ):
        if key in fields and fields[key] is not None:
            updates[key] = fields[key]

    if "deadline" in fields:
        updates["deadline"] = _normalize_utc(fields["deadline"])
    if "start_time" in fields:
        updates["start_time"] = _normalize_utc(fields["start_time"])

    final_start = updates.get("start_time", _normalize_utc(existing.get("start_time")))
    final_deadline = updates.get("deadline", _normalize_utc(existing.get("deadline")))
    if final_start and final_deadline and final_start > final_deadline:
        raise AppError(
            "Task start_time cannot be later than deadline.",
            status_code=422,
            error_code="invalid_date_range",
        )

    if updates.get("status") == "Completed" and existing.get("status") != "Completed":
        updates["completed_at"] = utc_now()
    elif "status" in updates and updates["status"] != "Completed":
        updates["completed_at"] = None

    if not updates:
        return serialize_task(existing)

    previous_deadline = _normalize_utc(existing.get("deadline"))
    previous_start = _normalize_utc(existing.get("start_time"))
    updates["updated_at"] = utc_now()
    db[TASKS_COLLECTION].update_one(
        {"_id": existing["_id"], "user_id": user_id},
        {"$set": updates},
    )
    updated = _get_owned_task(db, user_id, task_id)
    current_deadline = _normalize_utc(updated.get("deadline"))
    current_start = _normalize_utc(updated.get("start_time"))
    schedule_changed = current_deadline != previous_deadline or current_start != previous_start
    status = str(updated.get("status", "Pending")).lower()
    if schedule_changed or status in ("completed", "cancelled"):
        _invalidate_task_reminders(db, user_id, task_id)
    if status == "completed" and str(existing.get("status", "")).lower() != "completed":
        action = "completed"
    elif schedule_changed:
        action = "rescheduled"
    else:
        action = "updated"
    _record_task_activity(db, user_id, updated, action)
    _process_user_reminders(db, user_id)
    return serialize_task(updated)


def delete_task(db: Any, user_id: Any, task_id: str) -> None:
    existing = _get_owned_task(db, user_id, task_id)
    result = db[TASKS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})
    if result is not None and getattr(result, "deleted_count", 1) == 0:
        raise NotFoundError("Task not found.")
    _invalidate_task_reminders(db, user_id, task_id)
    _record_task_activity(db, user_id, existing, "deleted")


def complete_task(db: Any, user_id: Any, task_id: str) -> TaskResponse:
    existing = _get_owned_task(db, user_id, task_id)
    if str(existing.get("status", "")).lower() == "completed":
        return serialize_task(existing)
    now = utc_now()
    db[TASKS_COLLECTION].update_one(
        {"_id": existing["_id"], "user_id": user_id},
        {"$set": {"status": "Completed", "completed_at": now, "updated_at": now}},
    )
    completed = _get_owned_task(db, user_id, task_id)
    _invalidate_task_reminders(db, user_id, task_id)
    _record_task_activity(db, user_id, completed, "completed")
    return serialize_task(completed)


def postpone_task(
    db: Any, user_id: Any, task_id: str, payload: TaskPostponeRequest
) -> TaskResponse:
    existing = _get_owned_task(db, user_id, task_id)
    now = utc_now()
    new_deadline = _normalize_utc(payload.new_deadline)
    new_start = _normalize_utc(payload.new_start_time)

    if new_start and new_deadline and new_start > new_deadline:
        raise AppError(
            "Task new_start_time cannot be later than new_deadline.",
            status_code=422,
            error_code="invalid_date_range",
        )

    updates: Dict[str, Any] = {
        "status": "Postponed",
        "completed_at": None,
        "postpone_count": int(existing.get("postpone_count", 0)) + 1,
        "updated_at": now,
    }
    if new_deadline is not None:
        updates["deadline"] = new_deadline
    if new_start is not None:
        updates["start_time"] = new_start
    if payload.reason:
        updates["last_postpone_reason"] = payload.reason.strip()

    db[TASKS_COLLECTION].update_one(
        {"_id": existing["_id"], "user_id": user_id},
        {"$set": updates},
    )
    postponed = _get_owned_task(db, user_id, task_id)
    if _normalize_utc(existing.get("deadline")) != _normalize_utc(postponed.get("deadline")):
        _invalidate_task_reminders(db, user_id, task_id)
    _record_task_activity(db, user_id, postponed, "rescheduled")
    _process_user_reminders(db, user_id)
    return serialize_task(postponed)


def get_task_stats(db: Any, user_id: Any) -> TaskStatsResponse:
    tasks = list_tasks(db, user_id)
    total = len(tasks)
    completed = sum(1 for t in tasks if t.status == "Completed")
    pending = sum(1 for t in tasks if t.status == "Pending")
    in_progress = sum(1 for t in tasks if t.status == "In Progress")
    postponed = sum(1 for t in tasks if t.status == "Postponed")
    overdue = sum(1 for t in tasks if t.status == "Overdue")
    completion_rate = round((completed / total) * 100, 1) if total > 0 else 0.0

    return TaskStatsResponse(
        total=total,
        completed=completed,
        pending=pending,
        in_progress=in_progress,
        postponed=postponed,
        overdue=overdue,
        completion_rate=completion_rate,
    )
