from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.database.collections import (
    GOALS_COLLECTION,
    GOAL_MILESTONES_COLLECTION,
    HABIT_RECORDS_COLLECTION,
    ROUTINES_COLLECTION,
    SCHEDULE_ITEMS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    STUDY_TOPICS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    TASKS_COLLECTION,
    USERS_COLLECTION,
)
from app.schemas.analytics import AnalyticsRequest
from app.utils.time_utils import utc_now


def _date_value(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    if isinstance(value, datetime):
        return value.date()
    try:
        return date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None


def _task_status(task: Dict[str, Any], today: date) -> str:
    if task.get("status") == "Completed":
        return "Completed"
    deadline = _date_value(task.get("deadline"))
    if deadline is not None and deadline < today:
        return "Overdue"
    return str(task.get("status", "Pending"))


def _period_tasks(db: Any, user_id: Any, start: date, end: date) -> List[Dict[str, Any]]:
    tasks = []
    for task in db[TASKS_COLLECTION].find({"user_id": user_id}):
        created = _date_value(task.get("created_at"))
        completed = _date_value(task.get("completed_at"))
        if (created is not None and start <= created <= end) or (
            completed is not None and start <= completed <= end
        ):
            tasks.append(task)
    return tasks


def get_analytics(db: Any, user_id: Any, payload: AnalyticsRequest) -> Dict[str, Any]:
    if payload.end_date < payload.start_date:
        payload.end_date, payload.start_date = payload.start_date, payload.end_date
    today = date.today()
    tasks = _period_tasks(db, user_id, payload.start_date, payload.end_date)
    all_tasks = list(db[TASKS_COLLECTION].find({"user_id": user_id}))

    created = sum(
        1 for t in all_tasks
        if (d := _date_value(t.get("created_at"))) is not None
        and payload.start_date <= d <= payload.end_date
    )
    completed = sum(
        1 for t in all_tasks
        if (d := _date_value(t.get("completed_at"))) is not None
        and payload.start_date <= d <= payload.end_date
    )
    overdue = sum(
        1 for t in all_tasks
        if _task_status(t, today) == "Overdue"
    )
    pending = sum(
        1 for t in all_tasks
        if _task_status(t, today) not in ("Completed", "Overdue")
    )
    postponed = sum(int(t.get("postpone_count", 0)) for t in all_tasks)
    completion_rate = round(completed * 100 / created, 1) if created else 0.0

    time_spent = sum(
        int(t.get("actual_duration_minutes", 0) or 0)
        for t in all_tasks
        if (d := _date_value(t.get("completed_at"))) is not None
        and payload.start_date <= d <= payload.end_date
    )
    category_allocation: Dict[str, int] = {}
    for task in all_tasks:
        completed_day = _date_value(task.get("completed_at"))
        if completed_day is not None and payload.start_date <= completed_day <= payload.end_date:
            category = str(task.get("category", "Personal"))
            category_allocation[category] = category_allocation.get(category, 0) + int(
                task.get("actual_duration_minutes", 0) or 0
            )

    goals = list(db[GOALS_COLLECTION].find({"user_id": user_id}))
    goal_items = [
        {
            "goal_id": str(g["_id"]),
            "title": g["title"],
            "progress": int(g.get("progress_percentage", 0)),
            "status": g.get("status", "Active"),
            "target_date": str(g.get("target_date", "")),
        }
        for g in goals
    ]
    milestones = list(db[GOAL_MILESTONES_COLLECTION].find({"user_id": user_id}))
    milestone_completed = sum(
        1 for m in milestones
        if int(m.get("progress_percentage", 0)) == 100
    )

    habits = list(db[HABIT_RECORDS_COLLECTION].find({"user_id": user_id}))
    period_habits = [
        h for h in habits
        if (d := _date_value(h.get("record_date"))) is not None
        and payload.start_date <= d <= payload.end_date
    ]
    habits_completed = sum(1 for h in period_habits if h.get("completed"))
    habit_consistency = round(habits_completed * 100 / len(period_habits), 1) if period_habits else 0.0

    routines = list(db[ROUTINES_COLLECTION].find({"user_id": user_id, "is_active": True}))
    routine_completion = round(habits_completed * 100 / max(len(routines), 1), 1) if routines else 0.0

    schedule_items = list(db[SCHEDULE_ITEMS_COLLECTION].find({"user_id": user_id}))
    period_schedule = [
        item for item in schedule_items
        if (d := _date_value(item.get("start_utc"))) is not None
        and payload.start_date <= d <= payload.end_date
    ]
    completed_item_ids = {
        str(t["_id"]) for t in all_tasks
        if t.get("status") == "Completed"
        and payload.start_date <= (_date_value(t.get("completed_at")) or date.min) <= payload.end_date
    }
    adhered = sum(
        1 for item in period_schedule
        if item.get("task_id") is not None and str(item.get("task_id")) in completed_item_ids
    )
    missed = sum(
        1 for item in period_schedule
        if item.get("item_type") != "break" and item.get("locked") is not True
        and item.get("task_id") is not None
        and str(item.get("task_id")) not in completed_item_ids
    )
    schedule_adherence = round(adhered * 100 / len(period_schedule), 1) if period_schedule else 0.0

    user = db[USERS_COLLECTION].find_one({"_id": user_id}) or {}
    is_student = user.get("persona") == "student"
    study_sessions = (
        list(db[STUDY_SESSIONS_COLLECTION].find({"user_id": user_id}))
        if is_student else []
    )
    period_study = [
        s for s in study_sessions
        if (d := _date_value(s.get("scheduled_date"))) is not None
        and payload.start_date <= d <= payload.end_date
    ]
    completed_study = [s for s in period_study if s.get("status") == "Completed"]
    study_minutes = sum(int(s.get("duration_minutes", 0)) for s in completed_study)
    missed_study = sum(1 for s in period_study if s.get("status") == "Missed")

    revisions = (
        list(db[STUDY_REVISIONS_COLLECTION].find({"user_id": user_id}))
        if is_student else []
    )
    period_revisions = [
        r for r in revisions
        if (d := _date_value(r.get("scheduled_date"))) is not None
        and payload.start_date <= d <= payload.end_date
    ]
    revision_completed = sum(1 for r in period_revisions if r.get("status") == "Completed")

    study_topics = (
        list(db[STUDY_TOPICS_COLLECTION].find({"user_id": user_id}))
        if is_student else []
    )
    syllabus = round(
        sum(int(t.get("progress", 0)) for t in study_topics) / len(study_topics),
        1,
    ) if study_topics else 0.0
    exams = (
        list(db[STUDY_EXAMS_COLLECTION].find({"user_id": user_id}))
        if is_student else []
    )
    upcoming_exams = [
        {"title": e["title"], "exam_date": str(e["exam_date"])}
        for e in exams
        if (d := _date_value(e.get("exam_date"))) is not None and d >= today
    ]
    upcoming_exams.sort(key=lambda e: e["exam_date"])

    period = (payload.end_date - payload.start_date).days + 1
    previous_end = payload.start_date - timedelta(days=1)
    previous_start = previous_end - timedelta(days=period - 1)
    previous_tasks = _period_tasks(db, user_id, previous_start, previous_end)
    previous_completed = sum(
        1 for t in previous_tasks
        if t.get("status") == "Completed"
        and (d := _date_value(t.get("completed_at"))) is not None
        and previous_start <= d <= previous_end
    )
    previous_created = sum(
        1 for t in all_tasks
        if (d := _date_value(t.get("created_at"))) is not None
        and previous_start <= d <= previous_end
    )
    previous_completion_rate = round(previous_completed * 100 / previous_created, 1) if previous_created else 0.0

    result = {
        "period": {"start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat()},
        "tasks": {
            "created": created,
            "completed": completed,
            "pending": pending,
            "overdue": overdue,
            "postponed": postponed,
            "completion_rate": completion_rate,
        },
        "time": {
            "total_minutes": time_spent,
            "category_allocation": category_allocation,
        },
        "goals": {"items": goal_items, "active": sum(g["status"] == "Active" for g in goal_items),
                  "completed": sum(g["status"] == "Completed" for g in goal_items),
                  "milestones_completed": milestone_completed},
        "habits": {"completed_checkins": habits_completed, "consistency": habit_consistency,
                   "active_routines": len(routines), "routine_completion": routine_completion},
        "schedule": {"adherence": schedule_adherence, "scheduled_items": len(period_schedule),
                     "adhered_items": adhered, "missed_items": missed},
        "comparison": {
            "previous_period": {"start_date": previous_start.isoformat(), "end_date": previous_end.isoformat(),
                                "completion_rate": previous_completion_rate,
                                "tasks_created": previous_created,
                                "tasks_completed": previous_completed},
            "completion_rate_change": round(completion_rate - previous_completion_rate, 1),
        },
    }
    if is_student:
        result["study"] = {
            "minutes": study_minutes,
            "completed_sessions": len(completed_study),
            "missed_sessions": missed_study,
            "revision_completed": revision_completed,
            "revision_remaining": len(period_revisions) - revision_completed,
            "syllabus_completion": syllabus,
            "upcoming_examinations": upcoming_exams,
        }
    return result


def build_report(db: Any, user_id: Any, report_type: str, start: date, end: date, compare_previous: bool) -> Dict[str, Any]:
    analytics = get_analytics(db, user_id, AnalyticsRequest(
        start_date=start,
        end_date=end,
        compare_previous=compare_previous,
    ))
    return {
        "report_type": report_type,
        "period": analytics["period"],
        "summary": analytics,
        "generated_at": utc_now().isoformat(),
        "sufficient_data": (
            analytics["tasks"]["created"] > 0
            or analytics["goals"]["active"] > 0
            or analytics["habits"]["completed_checkins"] > 0
            or analytics.get("study", {}).get("completed_sessions", 0) > 0
        ),
    }


def report_csv(report: Dict[str, Any]) -> str:
    lines = [
        "section,metric,value",
        f"report,report_type,{report['report_type']}",
        f"period,start_date,{report['period']['start_date']}",
        f"period,end_date,{report['period']['end_date']}",
    ]
    summary = report["summary"]
    sections = ("tasks", "time", "goals", "habits", "schedule")
    if "study" in summary:
        sections += ("study",)
    for section in sections:
        value = summary[section]
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, (str, int, float, bool)):
                    lines.append(f"{section},{key},{item}")
    return "\n".join(lines) + "\n"
