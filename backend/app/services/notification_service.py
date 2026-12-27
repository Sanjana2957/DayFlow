import hashlib
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from typing import Any, Dict, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pymongo.errors import DuplicateKeyError

from app.database.collections import (
    GOALS_COLLECTION,
    GOAL_MILESTONES_COLLECTION,
    NOTIFICATIONS_COLLECTION,
    ROUTINES_COLLECTION,
    HABIT_RECORDS_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    SCHEDULE_ITEMS_COLLECTION,
    SCHEDULES_COLLECTION,
    TASKS_COLLECTION,
    USER_PREFERENCES_COLLECTION,
    USERS_COLLECTION,
)
from app.schemas.notification import (
    NotificationCreateRequest,
    NotificationResponse,
)
from app.utils.exceptions import AppError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            return None
    return None


def _serialize(doc: Dict[str, Any]) -> NotificationResponse:
    return NotificationResponse(
        id=str(doc["_id"]),
        user_id=str(doc["user_id"]),
        title=doc["title"],
        message=doc.get("message", ""),
        category=doc.get("category", "planner"),
        priority=doc.get("priority", "normal"),
        is_read=bool(doc.get("is_read", False)),
        scheduled_for=to_utc_iso(doc.get("scheduled_for")),
        created_at=to_utc_iso(doc.get("created_at")) or "",
        read_at=to_utc_iso(doc.get("read_at")),
        metadata={
            str(key): str(value)
            for key, value in (doc.get("metadata") or {}).items()
            if value is not None
        },
    )


def _get_prefs(db: Any, user_id: Any) -> Dict[str, Any]:
    pref = db[USER_PREFERENCES_COLLECTION].find_one({"user_id": user_id}) or {}
    return pref


def _quiet_hours_active(pref: Dict[str, Any], now: datetime) -> bool:
    np = pref.get("notification_preferences") or {}
    if not np.get("enabled", True):
        return True
    start = str(np.get("quiet_hours_start", "22:00"))
    end = str(np.get("quiet_hours_end", "07:00"))
    timezone_name = pref.get("timezone", "UTC")
    try:
        local_now = now.astimezone(ZoneInfo(timezone_name))
    except (ZoneInfoNotFoundError, ValueError):
        local_now = now.astimezone(timezone.utc)
    hhmm = local_now.strftime("%H:%M")
    if start <= end:
        return start <= hhmm < end
    return hhmm >= start or hhmm < end


def _timezone(pref: Dict[str, Any]) -> tzinfo:
    try:
        return ZoneInfo(pref.get("timezone", "UTC"))
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def _local_time(value: Any, default: str = "07:00") -> time:
    try:
        return time.fromisoformat(str(value or default))
    except ValueError:
        return time.fromisoformat(default)


def _local_datetime(day: date, value: Any, tz: tzinfo, default: str = "07:00") -> datetime:
    return datetime.combine(day, _local_time(value, default)).replace(tzinfo=tz)


def _defer_until_quiet_end(pref: Dict[str, Any], value: datetime) -> datetime:
    if not _quiet_hours_active(pref, value):
        return value.astimezone(timezone.utc)
    tz = _timezone(pref)
    local_value = value.astimezone(tz)
    np = pref.get("notification_preferences") or {}
    quiet_start = str(np.get("quiet_hours_start", "22:00"))
    quiet_end = str(np.get("quiet_hours_end", "07:00"))
    local_hhmm = local_value.strftime("%H:%M")
    if quiet_start <= quiet_end or local_hhmm < quiet_end:
        end_date = local_value.date()
    else:
        end_date = local_value.date() + timedelta(days=1)
    return _local_datetime(end_date, quiet_end, tz).astimezone(timezone.utc)


def _parse_scheduled_time(value: Any, day: date, tz: tzinfo, default: str) -> Optional[datetime]:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=tz).astimezone(timezone.utc)
        return value.astimezone(timezone.utc)
    if not isinstance(value, str) or not value:
        return None
    parsed = _parse_datetime(value)
    if parsed is not None:
        return parsed
    try:
        return _local_datetime(day, time.fromisoformat(value), tz, default).astimezone(timezone.utc)
    except ValueError:
        return None


def _create_if_missing(
    db: Any,
    user_id: Any,
    title: str,
    message: str,
    category: str,
    priority: str,
    dedup_key: str,
    scheduled_for: Optional[datetime] = None,
    metadata: Optional[Dict[str, str]] = None,
) -> Optional[NotificationResponse]:
    collection = db[NOTIFICATIONS_COLLECTION]
    if collection.find_one({"user_id": user_id, "dedup_key": dedup_key}) is not None:
        return None
    now = utc_now()
    doc = {
        "user_id": user_id,
        "title": title,
        "message": message,
        "category": category,
        "priority": priority,
        "is_read": False,
        "dedup_key": dedup_key,
        "scheduled_for": scheduled_for or now,
        "metadata": metadata or {},
        "created_at": now,
        "updated_at": now,
        "read_at": None,
    }
    try:
        result = collection.insert_one(doc)
    except DuplicateKeyError:
        return None
    doc["_id"] = result.inserted_id
    return _serialize(doc)


def create_notification(db: Any, user_id: Any, payload: NotificationCreateRequest) -> NotificationResponse:
    scheduled = _parse_datetime(payload.scheduled_for)
    result = _create_if_missing(
        db, user_id, payload.title, payload.message, payload.category, payload.priority,
        payload.dedup_key or f"manual:{payload.title}:{payload.scheduled_for or ''}:{utc_now().isoformat()}",
        scheduled, payload.metadata,
    )
    if result is None:
        raise AppError("Notification already exists.", status_code=409, error_code="duplicate_notification")
    return result


def record_task_activity(db: Any, user_id: Any, task: Dict[str, Any], action: str) -> Optional[NotificationResponse]:
    task_id = str(task.get("_id", ""))
    title = str(task.get("title", "Task"))
    event_time = _parse_datetime(task.get("updated_at") or task.get("created_at")) or utc_now()
    pref = _get_prefs(db, user_id)
    if action == "created":
        notification_title = "Task created successfully"
        message = title
    elif action == "completed":
        notification_title = "Task completed"
        message = f'"{title}" marked as complete.'
    elif action == "rescheduled":
        notification_title = "Task rescheduled"
        deadline = _parse_datetime(task.get("deadline"))
        if deadline is None:
            message = f'"{title}" was rescheduled without a deadline.'
        else:
            local_deadline = deadline.astimezone(_timezone(pref))
            message = f'"{title}" is now due {local_deadline.strftime("%b %d, %Y at %I:%M %p %Z")}.'
    elif action == "deleted":
        notification_title = "Task deleted"
        message = f'"{title}" was deleted.'
    else:
        notification_title = "Task updated"
        message = title

    return _create_if_missing(
        db,
        user_id,
        notification_title,
        message,
        "tasks",
        "normal",
        f"task-action:{task_id}:{action}:{event_time.isoformat()}",
        event_time,
        {
            "task_id": task_id,
            "task_event_type": action,
            "route": "/tasks" if action == "deleted" else f"/tasks?search={quote(title)}",
        },
    )


def invalidate_task_reminders(db: Any, user_id: Any, task_id: Any, reference_now: Optional[datetime] = None) -> int:
    now = reference_now or utc_now()
    task_id = str(task_id)
    reminder_prefixes = (
        "task-overdue:",
        "task-deadline:",
        "task-due-today:",
        "task-start:",
    )
    collection = db[NOTIFICATIONS_COLLECTION]
    invalidated = 0
    for doc in collection.find({"user_id": user_id, "category": "tasks"}):
        metadata = doc.get("metadata") or {}
        dedup_key = str(doc.get("dedup_key", ""))
        if (
            metadata.get("task_id") != task_id
            or not dedup_key.startswith(reminder_prefixes)
            or doc.get("is_read", False)
            or doc.get("is_dismissed", False)
        ):
            continue
        collection.update_one(
            {"_id": doc["_id"], "user_id": user_id},
            {"$set": {
                "is_dismissed": True,
                "dismissed_at": now,
                "superseded": True,
                "updated_at": now,
            }},
        )
        invalidated += 1
    return invalidated


def list_notifications(db: Any, user_id: Any, unread_only: bool = False) -> Dict[str, Any]:
    user = db[USERS_COLLECTION].find_one({"_id": user_id}) or {}
    is_student = user.get("persona") == "student"
    docs = [
        doc for doc in db[NOTIFICATIONS_COLLECTION].find({"user_id": user_id})
        if not doc.get("is_dismissed", False)
        and (is_student or doc.get("category") not in {"study", "exams"})
    ]
    docs.sort(
        key=lambda doc: _parse_datetime(doc.get("created_at"))
        or _parse_datetime(doc.get("scheduled_for"))
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    unread = sum(1 for doc in docs if not doc.get("is_read", False))
    visible = [doc for doc in docs if not unread_only or not doc.get("is_read", False)]
    return {"items": [_serialize(doc) for doc in visible], "unread_count": unread}


def mark_read(db: Any, user_id: Any, notification_id: str) -> NotificationResponse:
    try:
        oid = parse_object_id(notification_id)
    except ValueError as exc:
        raise AppError("Invalid notification identifier.", status_code=400, error_code="invalid_id") from exc
    doc = db[NOTIFICATIONS_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Notification not found.")
    now = utc_now()
    db[NOTIFICATIONS_COLLECTION].update_one(
        {"_id": oid, "user_id": user_id},
        {"$set": {"is_read": True, "read_at": now, "updated_at": now}},
    )
    return _serialize(db[NOTIFICATIONS_COLLECTION].find_one({"_id": oid, "user_id": user_id}))


def mark_all_read(db: Any, user_id: Any) -> Dict[str, int]:
    now = utc_now()
    count = 0
    for doc in db[NOTIFICATIONS_COLLECTION].find({"user_id": user_id}):
        if doc.get("is_read", False) or doc.get("is_dismissed", False):
            continue
        db[NOTIFICATIONS_COLLECTION].update_one(
            {"_id": doc["_id"], "user_id": user_id},
            {"$set": {"is_read": True, "read_at": now, "updated_at": now}},
        )
        count += 1
    return {"updated": count}


def delete_notification(db: Any, user_id: Any, notification_id: str) -> None:
    try:
        oid = parse_object_id(notification_id)
    except ValueError as exc:
        raise AppError("Invalid notification identifier.", status_code=400, error_code="invalid_id") from exc
    doc = db[NOTIFICATIONS_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Notification not found.")
    if doc.get("is_dismissed", False):
        return
    now = utc_now()
    db[NOTIFICATIONS_COLLECTION].update_one(
        {"_id": oid, "user_id": user_id},
        {"$set": {"is_dismissed": True, "dismissed_at": now, "updated_at": now}},
    )


def generate_reminders(db: Any, user_id: Any, reference_now: Optional[datetime] = None) -> Dict[str, Any]:
    now = reference_now or utc_now()
    user = db[USERS_COLLECTION].find_one({"_id": user_id}) or {}
    is_student = user.get("persona") == "student"
    pref = _get_prefs(db, user_id)
    np = pref.get("notification_preferences") or {}
    if not np.get("enabled", True):
        return {"created": 0, "reason": "notifications disabled"}
    quiet_active = _quiet_hours_active(pref, now)

    configured_categories = np.get("categories")
    allowed = set(configured_categories if configured_categories is not None else [
        "tasks", "appointments", "schedule", "goals", "habits", "exams", "study", "planner"
    ])
    lead_minutes = int(np.get("upcoming_task_minutes_before", 15))
    tz = _timezone(pref)
    local_now = now.astimezone(tz)
    today = local_now.date()
    wake_time = pref.get("wake_up_time", "07:00")
    created = 0

    if "tasks" in allowed and np.get("deadline_reminders", True):
        for task in db[TASKS_COLLECTION].find({"user_id": user_id}):
            status = str(task.get("status", "Pending")).lower()
            if status in ("completed", "cancelled"):
                continue
            deadline = _parse_datetime(task.get("deadline"))
            task_id = str(task["_id"])
            route = f"/tasks?search={quote(str(task.get('title', '')))}"
            metadata = {"task_id": task_id, "route": route}
            if deadline is None:
                if status == "overdue":
                    if _create_if_missing(
                        db, user_id, "Overdue task",
                        f'"{task["title"]}" is marked overdue.', "tasks", "high",
                        f"task-overdue:{task_id}:unknown",
                        _defer_until_quiet_end(pref, now), metadata,
                    ):
                        created += 1
            elif deadline < now:
                if _create_if_missing(
                    db, user_id, "Overdue task",
                    f'"{task["title"]}" is overdue and unfinished.', "tasks", "high",
                    f"task-overdue:{task_id}:{deadline.isoformat()}",
                    _defer_until_quiet_end(pref, now), metadata,
                ):
                    created += 1
            elif deadline.astimezone(tz).date() == today:
                due_today_at = max(
                    now,
                    _local_datetime(today, wake_time, tz).astimezone(timezone.utc),
                )
                if _create_if_missing(
                    db, user_id, "Task due today",
                    f'"{task["title"]}" is due today at '
                    f'{deadline.astimezone(tz).strftime("%I:%M %p").lstrip("0")}.',
                    "tasks", "normal",
                    f"task-due-today:{task_id}:{deadline.isoformat()}",
                    _defer_until_quiet_end(pref, due_today_at), metadata,
                ):
                    created += 1
            else:
                deadline_reminder_at = max(
                    now,
                    deadline - timedelta(minutes=lead_minutes),
                )
                local_deadline = deadline.astimezone(tz)
                if _create_if_missing(
                    db, user_id, "Task deadline approaching",
                    f'"{task["title"]}" is due {local_deadline.strftime("%b %d, %Y at %I:%M %p %Z")}.',
                    "tasks", "normal",
                    f"task-deadline:{task_id}:{deadline.isoformat()}",
                    _defer_until_quiet_end(pref, deadline_reminder_at), metadata,
                ):
                    created += 1

            start = _parse_datetime(task.get("start_time"))
            if start is not None and start > now and (deadline is None or deadline >= now):
                start_reminder_at = max(now, start - timedelta(minutes=lead_minutes))
                if _create_if_missing(
                    db, user_id, "Scheduled task starting soon",
                    f'"{task["title"]}" is scheduled to start {start.astimezone(tz).strftime("%b %d, %Y at %I:%M %p %Z")}.',
                    "tasks", "normal",
                    f"task-start:{task_id}:{start.isoformat()}",
                    _defer_until_quiet_end(pref, start_reminder_at), metadata,
                ):
                    created += 1

    if quiet_active:
        return {"created": created, "deferred_for_quiet_hours": True}

    approved_schedule_ids = {
        schedule["_id"]
        for schedule in db[SCHEDULES_COLLECTION].find({"user_id": user_id})
        if schedule.get("status", "approved") == "approved"
    }
    if "appointments" in allowed or "schedule" in allowed:
        for item in db[SCHEDULE_ITEMS_COLLECTION].find({"user_id": user_id}):
            item_type = item.get("item_type")
            if item_type not in ("appointment", "routine"):
                continue
            if item.get("schedule_id") is not None and item.get("schedule_id") not in approved_schedule_ids:
                continue
            if item_type == "routine" and not np.get("break_reminders", True):
                continue
            start = _parse_datetime(item.get("start_utc"))
            category = "appointments" if item_type == "appointment" else "schedule"
            if category not in allowed or start is None or start < now:
                continue
            if start - now <= timedelta(minutes=lead_minutes):
                key = f"schedule-item:{item['_id']}:{start.isoformat()}"
                route_date = start.astimezone(tz).date().isoformat()
                if _create_if_missing(
                    db, user_id, "Upcoming scheduled activity",
                    f'"{item["title"]}" starts soon.', category, "high", key, start,
                    {"schedule_item_id": str(item["_id"]), "route": f"/calendar?date={route_date}"},
                ):
                    created += 1

    if "goals" in allowed:
        for goal in db[GOALS_COLLECTION].find({"user_id": user_id}):
            if goal.get("status") == "Completed":
                continue
            target = goal.get("target_date")
            try:
                target_date = date.fromisoformat(str(target))
            except (TypeError, ValueError):
                continue
            key = f"goal-deadline:{goal['_id']}:{target_date.isoformat()}"
            if target_date < today:
                title = "Goal target date passed"
                message = f'"{goal["title"]}" is still active after its target date.'
                key = f"goal-overdue:{goal['_id']}:{target_date.isoformat()}"
                scheduled = _local_datetime(target_date, wake_time, tz)
            elif target_date <= today + timedelta(days=1):
                label = "today" if target_date == today else "tomorrow"
                title = "Goal deadline approaching"
                message = f'"{goal["title"]}" has a target date {label}.'
                scheduled = _local_datetime(target_date - timedelta(days=1), wake_time, tz)
            else:
                continue
            if now >= scheduled.astimezone(timezone.utc) and _create_if_missing(
                db, user_id, title, message, "goals", "high" if target_date <= today else "normal",
                key, scheduled.astimezone(timezone.utc),
                {"goal_id": str(goal["_id"]), "route": "/goals"},
            ):
                created += 1

        for milestone in db[GOAL_MILESTONES_COLLECTION].find({"user_id": user_id}):
            try:
                target = date.fromisoformat(str(milestone["target_date"]))
            except (KeyError, TypeError, ValueError):
                continue
            if int(milestone.get("progress_percentage", 0)) < 100 and target <= today:
                key = f"milestone:{milestone['_id']}:{target.isoformat()}"
                if _create_if_missing(
                    db, user_id, "Milestone needs attention",
                    f'"{milestone["title"]}" is due and is not completed.',
                    "goals", "high", key, _local_datetime(target, wake_time, tz).astimezone(timezone.utc),
                    {"milestone_id": str(milestone["_id"]), "route": "/goals"},
                ):
                    created += 1

    if "habits" in allowed and np.get("break_reminders", True):
        for routine in db[ROUTINES_COLLECTION].find({"user_id": user_id, "is_active": True}):
            recurrence = routine.get("recurrence_days", [])
            weekday = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][today.weekday()]
            if weekday not in recurrence:
                continue
            record = db[HABIT_RECORDS_COLLECTION].find_one(
                {"user_id": user_id, "routine_id": str(routine["_id"]), "record_date": today.isoformat()}
            )
            if record and record.get("completed", False):
                continue
            start = _local_datetime(today, routine.get("start_time"), tz)
            end = _local_datetime(today, routine.get("end_time"), tz)
            reminder_at = start - timedelta(minutes=lead_minutes)
            if not reminder_at <= local_now <= start or end <= start:
                continue
            key = f"habit:{routine['_id']}:{today.isoformat()}"
            if _create_if_missing(
                db, user_id, "Habit reminder",
                f'"{routine["name"]}" is scheduled to start at {start.strftime("%H:%M")}.',
                "habits", "normal", key, start.astimezone(timezone.utc),
                {"routine_id": str(routine["_id"]), "route": "/goals"},
            ):
                created += 1

    if is_student and "exams" in allowed:
        for exam in db[STUDY_EXAMS_COLLECTION].find({"user_id": user_id}):
            try:
                exam_date = date.fromisoformat(str(exam["exam_date"]))
            except (KeyError, TypeError, ValueError):
                continue
            reminder_at = _local_datetime(exam_date - timedelta(days=7), wake_time, tz)
            if today <= exam_date <= today + timedelta(days=7) and local_now >= reminder_at:
                key = f"exam:{exam['_id']}:{exam_date.isoformat()}"
                days_until = (exam_date - today).days
                date_label = "today" if days_until == 0 else (
                    "tomorrow" if days_until == 1 else exam_date.isoformat()
                )
                if _create_if_missing(
                    db, user_id, "Upcoming examination",
                    f'"{exam["title"]}" is scheduled for {date_label}.',
                    "exams", "high", key, reminder_at.astimezone(timezone.utc),
                    {"exam_id": str(exam["_id"]), "route": "/study-planner"},
                ):
                    created += 1

    if is_student and "study" in allowed:
        for session in db[STUDY_SESSIONS_COLLECTION].find({"user_id": user_id}):
            status = str(session.get("status", "Scheduled")).lower()
            if status in ("completed", "cancelled"):
                continue
            try:
                session_date = date.fromisoformat(str(session["scheduled_date"]))
            except (KeyError, TypeError, ValueError):
                continue
            session_id = str(session["_id"])
            metadata = {"study_session_id": session_id, "route": "/study-planner"}
            if status == "missed":
                key = f"missed-study:{session_id}"
                title = "Missed study session"
                message = "This study session is marked missed and can be rescheduled."
                scheduled = _local_datetime(session_date, wake_time, tz)
                priority = "high"
            elif session_date < today:
                key = f"past-study:{session_id}:{session_date.isoformat()}"
                title = "Past study session needs review"
                message = f"This session from {session_date.isoformat()} is still marked {session.get('status', 'Scheduled')}."
                scheduled = _local_datetime(session_date, wake_time, tz)
                priority = "normal"
            elif session_date == today:
                start = _parse_scheduled_time(session.get("start_time"), session_date, tz, wake_time)
                if start is None:
                    start = _local_datetime(session_date, wake_time, tz).astimezone(timezone.utc)
                if start > now and start - now > timedelta(minutes=lead_minutes):
                    continue
                if start <= now and session.get("start_time"):
                    continue
                key = f"study-session:{session_id}:{session_date.isoformat()}"
                title = "Study session today"
                message = f"Your scheduled study session is due {start.astimezone(tz).strftime('%H:%M')}."
                scheduled = start
                priority = "normal"
            else:
                continue
            if _create_if_missing(
                db, user_id, title, message, "study", priority, key,
                scheduled.astimezone(timezone.utc), metadata,
            ):
                created += 1

        for revision in db[STUDY_REVISIONS_COLLECTION].find({"user_id": user_id}):
            status = str(revision.get("status", "Scheduled")).lower()
            if status in ("completed", "cancelled"):
                continue
            try:
                revision_date = date.fromisoformat(str(revision["scheduled_date"]))
            except (KeyError, TypeError, ValueError):
                continue
            revision_id = str(revision["_id"])
            scheduled = _local_datetime(revision_date, wake_time, tz).astimezone(timezone.utc)
            if status == "missed" or revision_date < today:
                key = f"missed-revision:{revision_id}:{revision_date.isoformat()}"
                title = "Missed revision session" if status == "missed" else "Past revision session needs review"
                message = f"Revision scheduled for {revision_date.isoformat()} is not marked completed."
                priority = "high"
            elif revision_date == today and now >= scheduled:
                key = f"revision:{revision_id}:{revision_date.isoformat()}"
                title = "Revision due today"
                message = "A scheduled revision session is due today."
                priority = "normal"
            else:
                continue
            if _create_if_missing(
                db, user_id, title, message, "study", priority, key, scheduled,
                {"revision_id": revision_id, "route": "/study-planner"},
            ):
                created += 1

    if "schedule" in allowed:
        for schedule in db[SCHEDULES_COLLECTION].find({"user_id": user_id}):
            if schedule.get("status", "approved") != "approved":
                continue
            schedule_id = str(schedule["_id"])
            schedule_date = str(schedule.get("schedule_date", ""))
            created_at = _parse_datetime(schedule.get("created_at"))
            if (
                int(schedule.get("version", 1)) > 1
                and created_at is not None
                and timedelta(0) <= now - created_at <= timedelta(days=1)
            ):
                if _create_if_missing(
                    db, user_id, "Schedule updated",
                    f"Your approved schedule for {schedule_date} has been updated.",
                    "schedule", "normal", f"schedule-updated:{schedule_id}", now,
                    {"schedule_id": schedule_id, "route": f"/calendar?date={schedule_date}"},
                ):
                    created += 1
            for index, conflict in enumerate(schedule.get("conflicts") or []):
                message = str(conflict.get("message", "")).strip()
                if not message or conflict.get("severity") not in ("warning", "error"):
                    continue
                fingerprint = hashlib.sha256(
                    f"{conflict.get('conflict_type', '')}:{message}".encode("utf-8")
                ).hexdigest()[:16]
                if _create_if_missing(
                    db, user_id, "Schedule conflict", message,
                    "schedule", "high" if conflict.get("severity") == "error" else "normal",
                    f"schedule-conflict:{schedule_id}:{index}:{fingerprint}", now,
                    {"schedule_id": schedule_id, "route": f"/calendar?date={schedule_date}"},
                ):
                    created += 1

    return {"created": created}


def generate_recommendation_notifications(
    db: Any,
    current_user: Dict[str, Any],
    settings: Any,
    reference_now: Optional[datetime] = None,
) -> Dict[str, Any]:
    now = reference_now or utc_now()
    user_id = current_user["_id"]
    pref = _get_prefs(db, user_id)
    np = pref.get("notification_preferences") or {}
    if not np.get("enabled", True) or _quiet_hours_active(pref, now):
        return {
            "created": 0,
            "source": "not_requested",
            "fallback_used": False,
            "warning": "Notifications are disabled or quiet hours are active.",
        }
    if "planner" not in set(np.get("categories") or []):
        return {
            "created": 0,
            "source": "not_requested",
            "fallback_used": False,
            "warning": "Planner recommendations are disabled in notification preferences.",
        }

    from app.services.ai_service import get_recommendations

    result = get_recommendations(db, current_user, settings)
    stats = result.data_summary
    has_relevant_data = (
        int(stats.get("total_tasks", 0)) > int(stats.get("completed_tasks", 0))
        or int(stats.get("active_goals", 0)) > 0
    )
    if not has_relevant_data:
        return {
            "created": 0,
            "source": result.source,
            "fallback_used": result.fallback_used,
            "warning": "No unfinished tasks or active goals are available for a grounded recommendation.",
        }

    local_now = now.astimezone(_timezone(pref))
    week_start = (local_now.date() - timedelta(days=local_now.weekday())).isoformat()
    task_records = list(db[TASKS_COLLECTION].find({"user_id": user_id}))
    goal_records = list(db[GOALS_COLLECTION].find({"user_id": user_id}))
    created = 0
    for recommendation in result.recommendations:
        grounded_in = recommendation.grounded_in.strip()
        if not grounded_in:
            continue
        evidence = " ".join(
            (
                recommendation.title,
                recommendation.reason,
                recommendation.action_hint,
                grounded_in,
            )
        ).casefold()
        linked_task = next(
            (
                task for task in task_records
                if str(task.get("title", "")).casefold() in evidence
                and task.get("title")
            ),
            None,
        )
        linked_goal = next(
            (
                goal for goal in goal_records
                if str(goal.get("title", "")).casefold() in evidence
                and goal.get("title")
            ),
            None,
        )
        if linked_task is None and linked_goal is None:
            continue
        fingerprint = hashlib.sha256(
            f"{recommendation.title}:{grounded_in}".encode("utf-8")
        ).hexdigest()[:16]
        content = f"{recommendation.reason.strip()} {recommendation.action_hint.strip()}".strip()
        rec_category = recommendation.category.strip().lower()
        linked_record = linked_goal if linked_goal is not None else linked_task
        route = (
            "/goals"
            if linked_goal is not None
            else f"/tasks?search={quote(str(linked_task['title']))}"
        )
        metadata = {
            "route": route,
            "source": result.source,
            "grounded_in": grounded_in[:500],
            "recommendation_category": rec_category,
        }
        if linked_goal is not None:
            metadata["goal_id"] = str(linked_record["_id"])
        else:
            metadata["task_id"] = str(linked_record["_id"])
        notification = _create_if_missing(
            db, user_id, recommendation.title[:160], content[:1000], "planner",
            "high" if recommendation.priority in ("High", "Critical") else "normal",
            f"planner-recommendation:{week_start}:{fingerprint}", now,
            metadata,
        )
        if notification:
            created += 1
    return {
        "created": created,
        "source": result.source,
        "fallback_used": result.fallback_used,
        "warning": result.warning,
    }


def generate_notifications_for_all_users(db: Any) -> int:
    total = 0
    user_ids = set(db[USERS_COLLECTION].distinct("_id"))
    user_ids.update(db[USER_PREFERENCES_COLLECTION].distinct("user_id"))
    user_ids.update(db[TASKS_COLLECTION].distinct("user_id"))
    for user_id in user_ids:
        total += int(generate_reminders(db, user_id).get("created", 0))
    return total
