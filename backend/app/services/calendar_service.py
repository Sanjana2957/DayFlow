from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.services.category_service import list_categories
from app.services.study_service import list_exams
from app.services.task_service import list_tasks
from app.utils.exceptions import AppError


def get_calendar_events(
    db: Any,
    user_id: Any,
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    include_exams: bool = False,
) -> Dict[str, List[Dict[str, Any]]]:
    """Return owned task events and, for students, owned examination dates."""
    today = datetime.now(timezone.utc).date()
    window_start = start_date or (today - timedelta(days=7))
    window_end = end_date or (today + timedelta(days=30))
    if window_end < window_start:
        raise AppError(
            "end date must be on or after start date.",
            status_code=422,
            error_code="invalid_date_range",
        )
    if (window_end - window_start).days > 366:
        raise AppError(
            "Calendar range cannot exceed 366 days.",
            status_code=422,
            error_code="invalid_date_range",
        )

    categories = list_categories(db, user_id)
    color_map = {c.name.lower(): c.color for c in categories}
    events: List[Dict[str, Any]] = []

    for task in list_tasks(db, user_id):
        color = color_map.get(task.category.lower(), "#6366F1")
        is_completed = task.status == "Completed"
        event_color = "#94A3B8" if is_completed else color
        border_color = "#64748B" if is_completed else color
        common_props = {
            "taskId": task.id,
            "category": task.category,
            "priority": task.priority,
            "status": task.status,
            "description": task.description,
            "durationMinutes": task.estimated_duration_minutes,
            "deadline": task.deadline,
        }

        start_dt = None
        if task.start_time:
            start_dt = datetime.fromisoformat(task.start_time.replace("Z", "+00:00"))
            if window_start <= start_dt.date() <= window_end:
                end_dt = start_dt + timedelta(minutes=task.estimated_duration_minutes)
                events.append(
                    {
                        "id": f"task-{task.id}",
                        "title": task.title,
                        "start": task.start_time,
                        "end": end_dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                        "allDay": False,
                        "backgroundColor": event_color,
                        "borderColor": border_color,
                        "extendedProps": {"eventType": "task", **common_props},
                    }
                )

        if task.deadline:
            deadline_dt = datetime.fromisoformat(task.deadline.replace("Z", "+00:00"))
            if (
                window_start <= deadline_dt.date() <= window_end
                and start_dt != deadline_dt
            ):
                events.append(
                    {
                        "id": f"deadline-{task.id}",
                        "title": f"Due: {task.title}",
                        "start": task.deadline,
                        "allDay": True,
                        "backgroundColor": event_color,
                        "borderColor": border_color,
                        "extendedProps": {"eventType": "deadline", **common_props},
                    }
                )

    if include_exams:
        for exam in list_exams(db, user_id):
            exam_date = date.fromisoformat(exam.exam_date)
            if window_start <= exam_date <= window_end:
                events.append(
                    {
                        "id": f"exam-{exam.id}",
                        "title": f"Exam: {exam.title}",
                        "start": exam.exam_date,
                        "allDay": True,
                        "backgroundColor": "#8B5CF6",
                        "borderColor": "#7C3AED",
                        "extendedProps": {
                            "eventType": "exam",
                            "examId": exam.id,
                            "subjectIds": exam.subject_ids,
                            "category": "Examination",
                            "description": exam.description,
                        },
                    }
                )

    return {"events": events}
