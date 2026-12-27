from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from app.database.collections import (
    GOALS_COLLECTION,
    ROUTINES_COLLECTION,
    STUDY_EXAMS_COLLECTION,
    STUDY_PLANS_COLLECTION,
    STUDY_REVISIONS_COLLECTION,
    STUDY_SESSIONS_COLLECTION,
    STUDY_SUBJECTS_COLLECTION,
    STUDY_TOPICS_COLLECTION,
)
from app.scheduler.models import CandidateTask
from app.schemas.planner import PlannerGenerateRequest
from app.schemas.study import *
from app.services.planner_service import generate_schedule_preview
from app.utils.exceptions import AppError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now
from bson import ObjectId
import secrets


def _oid(value: str, label: str) -> ObjectId:
    try:
        return parse_object_id(value)
    except ValueError as exc:
        raise AppError(f"Invalid {label} identifier.", status_code=400, error_code="invalid_id") from exc


def _owned(db: Any, collection: str, user_id: Any, item_id: str, label: str) -> Dict[str, Any]:
    doc = db[collection].find_one({"_id": _oid(item_id, label), "user_id": user_id})
    if doc is None:
        raise NotFoundError(f"{label.title()} not found.")
    return doc


def _date(value: Any) -> Optional[str]:
    return value.isoformat() if hasattr(value, "isoformat") else (str(value) if value is not None else None)


def serialize_subject(doc: Dict[str, Any]) -> SubjectResponse:
    return SubjectResponse(
        id=str(doc["_id"]), user_id=str(doc["user_id"]), name=doc["name"],
        description=doc.get("description", ""), color=doc.get("color", "#4F46E5"),
        difficulty=doc.get("difficulty", "Medium"), confidence=int(doc.get("confidence", 50)),
        priority=doc.get("priority", "Medium"), created_at=to_utc_iso(doc.get("created_at")) or "",
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_subject(db: Any, user_id: Any, payload: SubjectCreateRequest) -> SubjectResponse:
    now = utc_now()
    doc = {"user_id": user_id, **payload.model_dump(), "created_at": now, "updated_at": now}
    try:
        res = db[STUDY_SUBJECTS_COLLECTION].insert_one(doc)
    except Exception as exc:
        if "duplicate" in str(exc).lower():
            raise AppError("A subject with that name already exists.", status_code=409, error_code="duplicate_subject") from exc
        raise
    doc["_id"] = res.inserted_id
    return serialize_subject(doc)


def list_subjects(db: Any, user_id: Any) -> List[SubjectResponse]:
    docs = list(db[STUDY_SUBJECTS_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: ({"Low": 3, "Medium": 2, "High": 1, "Critical": 0}.get(d.get("priority"), 2), d["name"].lower()))
    return [serialize_subject(d) for d in docs]


def get_subject(db: Any, user_id: Any, item_id: str) -> SubjectResponse:
    return serialize_subject(_owned(db, STUDY_SUBJECTS_COLLECTION, user_id, item_id, "subject"))


def update_subject(db: Any, user_id: Any, item_id: str, payload: SubjectUpdateRequest) -> SubjectResponse:
    existing = _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, item_id, "subject")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return serialize_subject(existing)
    updates["updated_at"] = utc_now()
    db[STUDY_SUBJECTS_COLLECTION].update_one({"_id": existing["_id"], "user_id": user_id}, {"$set": updates})
    return serialize_subject(db[STUDY_SUBJECTS_COLLECTION].find_one({"_id": existing["_id"]}))


def delete_subject(db: Any, user_id: Any, item_id: str) -> None:
    existing = _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, item_id, "subject")
    topic_collection = db[STUDY_TOPICS_COLLECTION]
    if hasattr(topic_collection, "delete_many"):
        topic_collection.delete_many({"user_id": user_id, "subject_id": str(existing["_id"])})
    db[STUDY_SUBJECTS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def serialize_topic(doc: Dict[str, Any]) -> TopicResponse:
    return TopicResponse(
        id=str(doc["_id"]), user_id=str(doc["user_id"]), subject_id=str(doc["subject_id"]),
        chapter=doc.get("chapter", ""), title=doc["title"], description=doc.get("description", ""),
        priority=doc.get("priority", "Medium"), difficulty=doc.get("difficulty", "Medium"),
        estimated_duration_minutes=int(doc.get("estimated_duration_minutes", 45)),
        target_date=_date(doc.get("target_date")), status=doc.get("status", "Pending"),
        progress=int(doc.get("progress", 0)), confidence=int(doc.get("confidence", 50)),
        needs_review=bool(doc.get("needs_review", False)),
        completed_at=to_utc_iso(doc.get("completed_at")),
        created_at=to_utc_iso(doc.get("created_at")) or "", updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_topic(db: Any, user_id: Any, payload: TopicCreateRequest) -> TopicResponse:
    _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, payload.subject_id, "subject")
    now = utc_now()
    data = payload.model_dump()
    data["subject_id"] = payload.subject_id
    data["target_date"] = payload.target_date.isoformat() if payload.target_date else None
    if payload.status == "Completed" or payload.progress == 100:
        data["status"] = "Completed"
        data["progress"] = 100
        data["completed_at"] = now
    doc = {"user_id": user_id, **data, "created_at": now, "updated_at": now}
    res = db[STUDY_TOPICS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_topic(doc)


def list_topics(db: Any, user_id: Any, subject_id: Optional[str] = None) -> List[TopicResponse]:
    query: Dict[str, Any] = {"user_id": user_id}
    if subject_id:
        query["subject_id"] = subject_id
    docs = list(db[STUDY_TOPICS_COLLECTION].find(query))
    rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    docs.sort(key=lambda d: (rank.get(d.get("priority"), 2), d.get("target_date") or "9999-12-31", d["title"].lower()))
    return [serialize_topic(d) for d in docs]


def get_topic(db: Any, user_id: Any, item_id: str) -> TopicResponse:
    return serialize_topic(_owned(db, STUDY_TOPICS_COLLECTION, user_id, item_id, "topic"))


def update_topic(db: Any, user_id: Any, item_id: str, payload: TopicUpdateRequest) -> TopicResponse:
    existing = _owned(db, STUDY_TOPICS_COLLECTION, user_id, item_id, "topic")
    updates = payload.model_dump(exclude_unset=True)
    if "subject_id" in updates:
        _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, updates["subject_id"], "subject")
    if "target_date" in updates:
        updates["target_date"] = updates["target_date"].isoformat() if updates["target_date"] else None
    if updates.get("progress") == 100 or updates.get("status") == "Completed":
        updates["progress"] = 100
        updates["status"] = "Completed"
        updates["completed_at"] = utc_now()
    if not updates:
        return serialize_topic(existing)
    updates["updated_at"] = utc_now()
    db[STUDY_TOPICS_COLLECTION].update_one({"_id": existing["_id"], "user_id": user_id}, {"$set": updates})
    return serialize_topic(db[STUDY_TOPICS_COLLECTION].find_one({"_id": existing["_id"]}))


def delete_topic(db: Any, user_id: Any, item_id: str) -> None:
    existing = _owned(db, STUDY_TOPICS_COLLECTION, user_id, item_id, "topic")
    db[STUDY_SESSIONS_COLLECTION].delete_many({"user_id": user_id, "topic_id": item_id})
    db[STUDY_REVISIONS_COLLECTION].delete_many({"user_id": user_id, "topic_id": item_id})
    db[STUDY_TOPICS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def serialize_exam(doc: Dict[str, Any]) -> ExaminationResponse:
    return ExaminationResponse(
        id=str(doc["_id"]), user_id=str(doc["user_id"]), title=doc["title"],
        description=doc.get("description", ""), exam_date=_date(doc["exam_date"]) or "",
        subject_ids=[str(v) for v in doc.get("subject_ids", [])],
        created_at=to_utc_iso(doc.get("created_at")) or "", updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_exam(db: Any, user_id: Any, payload: ExaminationCreateRequest) -> ExaminationResponse:
    for subject_id in payload.subject_ids:
        _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, subject_id, "subject")
    now = utc_now()
    doc = {"user_id": user_id, "title": payload.title, "description": payload.description,
           "exam_date": payload.exam_date.isoformat(), "subject_ids": payload.subject_ids,
           "created_at": now, "updated_at": now}
    res = db[STUDY_EXAMS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_exam(doc)


def list_exams(db: Any, user_id: Any) -> List[ExaminationResponse]:
    docs = list(db[STUDY_EXAMS_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: d.get("exam_date", ""))
    return [serialize_exam(d) for d in docs]


def get_exam(db: Any, user_id: Any, item_id: str) -> ExaminationResponse:
    return serialize_exam(_owned(db, STUDY_EXAMS_COLLECTION, user_id, item_id, "examination"))


def update_exam(db: Any, user_id: Any, item_id: str, payload: ExaminationUpdateRequest) -> ExaminationResponse:
    existing = _owned(db, STUDY_EXAMS_COLLECTION, user_id, item_id, "examination")
    updates = payload.model_dump(exclude_unset=True)
    if "subject_ids" in updates:
        for subject_id in updates["subject_ids"]:
            _owned(db, STUDY_SUBJECTS_COLLECTION, user_id, subject_id, "subject")
    if "exam_date" in updates:
        updates["exam_date"] = updates["exam_date"].isoformat()
    if updates:
        updates["updated_at"] = utc_now()
        db[STUDY_EXAMS_COLLECTION].update_one({"_id": existing["_id"], "user_id": user_id}, {"$set": updates})
    return serialize_exam(db[STUDY_EXAMS_COLLECTION].find_one({"_id": existing["_id"]}))


def delete_exam(db: Any, user_id: Any, item_id: str) -> None:
    existing = _owned(db, STUDY_EXAMS_COLLECTION, user_id, item_id, "examination")
    db[STUDY_EXAMS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def serialize_session(doc: Dict[str, Any]) -> StudySessionResponse:
    return StudySessionResponse(
        id=str(doc["_id"]), user_id=str(doc["user_id"]), topic_id=str(doc["topic_id"]),
        scheduled_date=_date(doc["scheduled_date"]) or "", start_time=doc.get("start_time"),
        end_time=doc.get("end_time"), status=doc.get("status", "Scheduled"),
        duration_minutes=int(doc.get("duration_minutes", 45)), source=doc.get("source", "manual"),
        created_at=to_utc_iso(doc.get("created_at")) or "", updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_session(db: Any, user_id: Any, payload: StudySessionCreateRequest) -> StudySessionResponse:
    topic = _owned(db, STUDY_TOPICS_COLLECTION, user_id, payload.topic_id, "topic")
    now = utc_now()
    doc = {"user_id": user_id, **payload.model_dump(), "scheduled_date": payload.scheduled_date.isoformat(),
           "duration_minutes": payload.duration_minutes or int(topic.get("estimated_duration_minutes", 45)),
           "source": "manual", "created_at": now, "updated_at": now}
    res = db[STUDY_SESSIONS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_session(doc)


def list_sessions(db: Any, user_id: Any) -> List[StudySessionResponse]:
    docs = list(db[STUDY_SESSIONS_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: d.get("scheduled_date", ""))
    return [serialize_session(d) for d in docs]


def update_session(db: Any, user_id: Any, item_id: str, payload: StudySessionUpdateRequest) -> StudySessionResponse:
    existing = _owned(db, STUDY_SESSIONS_COLLECTION, user_id, item_id, "study session")
    updates = payload.model_dump(exclude_unset=True)
    if "scheduled_date" in updates:
        updates["scheduled_date"] = updates["scheduled_date"].isoformat()
    if updates.get("status") == "Completed":
        topic_id = existing["topic_id"]
        oid = _oid(topic_id, "topic")
        db[STUDY_TOPICS_COLLECTION].update_one(
            {"_id": oid, "user_id": user_id},
            {"$set": {"progress": 100, "status": "Completed", "completed_at": utc_now(), "updated_at": utc_now()}},
        )
    if updates:
        updates["updated_at"] = utc_now()
        db[STUDY_SESSIONS_COLLECTION].update_one({"_id": existing["_id"], "user_id": user_id}, {"$set": updates})
    return serialize_session(db[STUDY_SESSIONS_COLLECTION].find_one({"_id": existing["_id"]}))


def delete_session(db: Any, user_id: Any, item_id: str) -> None:
    existing = _owned(db, STUDY_SESSIONS_COLLECTION, user_id, item_id, "study session")
    db[STUDY_SESSIONS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def serialize_revision(doc: Dict[str, Any]) -> RevisionResponse:
    return RevisionResponse(
        id=str(doc["_id"]), user_id=str(doc["user_id"]), topic_id=str(doc["topic_id"]),
        scheduled_date=_date(doc["scheduled_date"]) or "", interval_days=int(doc.get("interval_days", 1)),
        confidence=int(doc.get("confidence", 50)), understanding=int(doc.get("understanding", 50)),
        status=doc.get("status", "Scheduled"), completed_at=to_utc_iso(doc.get("completed_at")),
        created_at=to_utc_iso(doc.get("created_at")) or "", updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_revision(db: Any, user_id: Any, payload: RevisionCreateRequest) -> RevisionResponse:
    _owned(db, STUDY_TOPICS_COLLECTION, user_id, payload.topic_id, "topic")
    now = utc_now()
    doc = {"user_id": user_id, **payload.model_dump(), "scheduled_date": payload.scheduled_date.isoformat(),
           "completed_at": now if payload.status == "Completed" else None, "created_at": now, "updated_at": now}
    res = db[STUDY_REVISIONS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_revision(doc)


def list_revisions(db: Any, user_id: Any) -> List[RevisionResponse]:
    docs = list(db[STUDY_REVISIONS_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: d.get("scheduled_date", ""))
    return [serialize_revision(d) for d in docs]


def update_revision(db: Any, user_id: Any, item_id: str, payload: RevisionUpdateRequest) -> RevisionResponse:
    existing = _owned(db, STUDY_REVISIONS_COLLECTION, user_id, item_id, "revision")
    updates = payload.model_dump(exclude_unset=True)
    if "scheduled_date" in updates:
        updates["scheduled_date"] = updates["scheduled_date"].isoformat()
    if updates.get("status") == "Completed":
        updates["completed_at"] = utc_now()
    if updates:
        updates["updated_at"] = utc_now()
        db[STUDY_REVISIONS_COLLECTION].update_one({"_id": existing["_id"], "user_id": user_id}, {"$set": updates})
    return serialize_revision(db[STUDY_REVISIONS_COLLECTION].find_one({"_id": existing["_id"]}))


def delete_revision(db: Any, user_id: Any, item_id: str) -> None:
    existing = _owned(db, STUDY_REVISIONS_COLLECTION, user_id, item_id, "revision")
    db[STUDY_REVISIONS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def preview_study_schedule(db: Any, current_user: Dict[str, Any], payload: StudySchedulePreviewRequest) -> Dict[str, Any]:
    user_id = current_user["_id"]
    topic_docs = list(db[STUDY_TOPICS_COLLECTION].find({"user_id": user_id}))
    if payload.exam_id:
        exam = _owned(db, STUDY_EXAMS_COLLECTION, user_id, payload.exam_id, "examination")
        allowed = set(str(v) for v in exam.get("subject_ids", []))
        topic_docs = [d for d in topic_docs if str(d["subject_id"]) in allowed]
    elif payload.subject_name:
        subjects = list(db[STUDY_SUBJECTS_COLLECTION].find({"user_id": user_id}))
        wanted = payload.subject_name.strip().casefold()
        allowed = {
            str(subject["_id"])
            for subject in subjects
            if str(subject.get("name", "")).strip().casefold() == wanted
        }
        topic_docs = [d for d in topic_docs if str(d["subject_id"]) in allowed]
    incomplete = [d for d in topic_docs if d.get("status") != "Completed" and int(d.get("progress", 0)) < 100]
    if not incomplete:
        return {"preview_token": "", "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat(),
                "days": [], "unscheduled_topics": [], "revision_sessions": [],
                "summary": {"reason": "No incomplete topics are available.", "scheduled_minutes": 0, "revision_minutes": 0}}

    priority_rank = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3}
    difficulty_rank = {"Very Hard": 0, "Hard": 1, "Medium": 2, "Easy": 3}
    incomplete.sort(key=lambda d: (
        priority_rank.get(d.get("priority"), 2),
        difficulty_rank.get(d.get("difficulty"), 2),
        d.get("target_date") or "9999-12-31",
        d["title"].lower(),
    ))

    days: List[Dict[str, Any]] = []
    unscheduled_topics: List[str] = []
    scheduled_topic_ids: set[str] = set()
    for day_offset in range((payload.end_date - payload.start_date).days + 1):
        day = payload.start_date + timedelta(days=day_offset)
        candidates: List[CandidateTask] = []
        remaining = payload.max_minutes_per_day
        for d in incomplete:
            topic_key = str(d["_id"])
            if topic_key in scheduled_topic_ids:
                continue
            if remaining <= 0:
                break
            dur = min(int(d.get("estimated_duration_minutes", 45)), remaining)
            if dur >= 5:
                candidates.append(CandidateTask(
                    task_id=f"study-{topic_key}",
                    title=f"{d['title']} ({d.get('chapter') or 'Study'})",
                    category="Academic",
                    priority=d.get("priority", "Medium"),
                    status="Pending",
                    estimated_duration_minutes=dur,
                    deadline=datetime.combine(payload.end_date, datetime.min.time(), tzinfo=timezone.utc),
                ))
                remaining -= dur
                scheduled_topic_ids.add(topic_key)
        preview = generate_schedule_preview(
            db=db,
            current_user=current_user,
            payload=PlannerGenerateRequest(schedule_date=day),
            extra_candidates=candidates,
        )
        study_items = [i.model_dump() for i in preview.items if i.task_id and str(i.task_id).startswith("study-")]
        days.append({"date": day.isoformat(), "items": study_items, "conflicts": [c.model_dump() for c in preview.conflicts],
                     "available_minutes": preview.available_minutes})

    revision_sessions: List[Dict[str, Any]] = []
    revision_intervals = [1, 3, 7]
    for d in incomplete:
        if d.get("needs_review") or d.get("difficulty") in ("Hard", "Very Hard") or int(d.get("confidence", 50)) < 60:
            base = payload.start_date
            for interval in revision_intervals:
                scheduled = base + timedelta(days=interval)
                if scheduled <= payload.end_date:
                    revision_sessions.append({
                        "topic_id": str(d["_id"]), "scheduled_date": scheduled.isoformat(),
                        "interval_days": interval, "status": "Scheduled",
                        "duration_minutes": min(30, int(d.get("estimated_duration_minutes", 45))),
                    })

    token = secrets.token_urlsafe(24)
    now = utc_now()
    plan_doc = {
        "user_id": user_id, "preview_token": token, "status": "preview",
        "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat(),
        "exam_id": payload.exam_id, "days": days, "revision_sessions": revision_sessions,
        "created_at": now, "updated_at": now,
    }
    db[STUDY_PLANS_COLLECTION].insert_one(plan_doc)
    scheduled_minutes = sum(
        int(
            (datetime.fromisoformat(i["end_utc"].replace("Z", "+00:00")) -
             datetime.fromisoformat(i["start_utc"].replace("Z", "+00:00"))).total_seconds() // 60
        )
        for d in days
        for i in d["items"]
    )
    return {
        "preview_token": token, "start_date": payload.start_date.isoformat(), "end_date": payload.end_date.isoformat(),
        "days": days, "unscheduled_topics": unscheduled_topics, "revision_sessions": revision_sessions,
        "summary": {
            "reason": "Deterministic preview based on incomplete, difficult, and deadline-sensitive topics.",
            "scheduled_items": sum(len(d["items"]) for d in days),
            "revision_sessions": len(revision_sessions),
            "scheduled_minutes": scheduled_minutes,
        },
    }


def apply_study_schedule_preview(db: Any, user_id: Any, payload: StudyScheduleApplyRequest) -> Dict[str, Any]:
    plan = db[STUDY_PLANS_COLLECTION].find_one({"user_id": user_id, "preview_token": payload.preview_token, "status": "preview"})
    if plan is None:
        raise AppError("Study preview not found or already applied.", status_code=404, error_code="preview_not_found")

    now = utc_now()
    created_sessions = []
    for day in plan.get("days", []):
        for item in day.get("items", []):
            topic_id = str(item.get("task_id", "")).replace("study-", "")
            if not topic_id:
                continue
            topic = db[STUDY_TOPICS_COLLECTION].find_one({"_id": _oid(topic_id, "topic"), "user_id": user_id})
            if topic is None:
                continue
            duration = int((datetime.fromisoformat(item["end_utc"].replace("Z", "+00:00")) -
                            datetime.fromisoformat(item["start_utc"].replace("Z", "+00:00"))).total_seconds() // 60)
            doc = {"user_id": user_id, "topic_id": topic_id, "scheduled_date": day["date"],
                   "start_time": item["start_utc"], "end_time": item["end_utc"],
                   "status": "Scheduled", "duration_minutes": duration,
                   "source": "study_preview", "created_at": now, "updated_at": now}
            res = db[STUDY_SESSIONS_COLLECTION].insert_one(doc)
            doc["_id"] = res.inserted_id
            created_sessions.append(serialize_session(doc).model_dump())

    created_revisions = []
    for revision in plan.get("revision_sessions", []):
        doc = {"user_id": user_id, **revision, "interval_days": int(revision["interval_days"]),
               "confidence": 50, "understanding": 50, "completed_at": None, "created_at": now, "updated_at": now}
        res = db[STUDY_REVISIONS_COLLECTION].insert_one(doc)
        doc["_id"] = res.inserted_id
        created_revisions.append(serialize_revision(doc).model_dump())
    db[STUDY_PLANS_COLLECTION].update_one(
        {"_id": plan["_id"], "user_id": user_id},
        {"$set": {"status": "applied", "applied_at": now, "updated_at": now}},
    )
    return {"preview_token": payload.preview_token, "applied": True,
            "study_sessions": created_sessions, "revision_sessions": created_revisions}


def adapt_missed_sessions(db: Any, user_id: Any, from_date: date) -> Dict[str, Any]:
    missed = list(db[STUDY_SESSIONS_COLLECTION].find({"user_id": user_id, "status": "Missed",
                                                       "scheduled_date": {"$lte": from_date.isoformat()}}))
    redistributions = []
    for session in missed:
        redistributions.append({
            "session_id": str(session["_id"]),
            "topic_id": str(session["topic_id"]),
            "original_date": str(session["scheduled_date"]),
            "suggested_status": "redistribute",
        })
    return {"missed_count": len(missed), "redistributions": redistributions}


def get_study_analytics(db: Any, user_id: Any) -> Dict[str, Any]:
    subjects = list(db[STUDY_SUBJECTS_COLLECTION].find({"user_id": user_id}))
    topics = list(db[STUDY_TOPICS_COLLECTION].find({"user_id": user_id}))
    exams = list(db[STUDY_EXAMS_COLLECTION].find({"user_id": user_id}))
    sessions = list(db[STUDY_SESSIONS_COLLECTION].find({"user_id": user_id}))
    revisions = list(db[STUDY_REVISIONS_COLLECTION].find({"user_id": user_id}))
    today = date.today()
    week_start = today - timedelta(days=today.weekday())
    completed_topics = [t for t in topics if t.get("status") == "Completed" or int(t.get("progress", 0)) == 100]
    completed_sessions = [s for s in sessions if s.get("status") == "Completed"]
    missed_sessions = [s for s in sessions if s.get("status") == "Missed"]
    week_sessions = [s for s in completed_sessions if str(s.get("scheduled_date", "")) >= week_start.isoformat()]
    subject_progress = []
    for subject in subjects:
        st = [t for t in topics if str(t["subject_id"]) == str(subject["_id"])]
        progress = int(sum(int(t.get("progress", 0)) for t in st) / len(st)) if st else 0
        subject_progress.append({"subject_id": str(subject["_id"]), "name": subject["name"], "progress": progress,
                                 "topics_completed": sum(1 for t in st if t.get("status") == "Completed"),
                                 "topics_remaining": len([t for t in st if t.get("status") != "Completed"])})
    upcoming_exams = sorted(
        [e for e in exams if str(e["exam_date"]) >= today.isoformat()],
        key=lambda e: e["exam_date"],
    )
    completed_revisions = sum(1 for r in revisions if r.get("status") == "Completed")
    return {
        "total_study_minutes": sum(int(s.get("duration_minutes", 0)) for s in completed_sessions),
        "weekly_study_minutes": sum(int(s.get("duration_minutes", 0)) for s in week_sessions),
        "daily_study_minutes": sum(int(s.get("duration_minutes", 0)) for s in completed_sessions
                                   if str(s.get("scheduled_date", "")) == today.isoformat()),
        "subject_progress": subject_progress,
        "syllabus_completion_percentage": int(sum(int(t.get("progress", 0)) for t in topics) / len(topics)) if topics else 0,
        "upcoming_examinations": [serialize_exam(e).model_dump() for e in upcoming_exams],
        "topics_completed": len(completed_topics),
        "topics_remaining": len(topics) - len(completed_topics),
        "revision_completion": {"completed": completed_revisions, "remaining": len(revisions) - completed_revisions,
                                "percentage": int(completed_revisions * 100 / len(revisions)) if revisions else 0},
        "study_consistency": len({str(s.get("scheduled_date")) for s in completed_sessions}),
        "missed_study_sessions": len(missed_sessions),
    }
