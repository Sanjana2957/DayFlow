from datetime import date
from typing import Any, Dict, List, Optional

from app.database.collections import GOALS_COLLECTION
from app.database.collections import GOAL_MILESTONES_COLLECTION
from app.schemas.goal import GoalCreateRequest, GoalResponse, GoalUpdateRequest
from app.schemas.goal import GoalMilestoneCreateRequest, GoalMilestoneUpdateRequest, GoalMilestoneResponse
from app.utils.exceptions import AppError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now


def serialize_goal(doc: Dict[str, Any]) -> GoalResponse:
    return GoalResponse(
        id=str(doc["_id"]),
        user_id=str(doc["user_id"]),
        title=doc["title"],
        description=doc.get("description", ""),
        category=doc.get("category", "Personal"),
        start_date=str(doc["start_date"]),
        target_date=str(doc["target_date"]),
        progress_percentage=int(doc.get("progress_percentage", 0)),
        status=doc.get("status", "Active"),
        created_at=to_utc_iso(doc.get("created_at")) or "",
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def _get_owned_goal(db: Any, user_id: Any, goal_id: str) -> Dict[str, Any]:
    try:
        oid = parse_object_id(goal_id)
    except ValueError as exc:
        raise AppError("Invalid goal identifier.", status_code=400, error_code="invalid_id") from exc

    doc = db[GOALS_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Goal not found.")
    return doc


def create_goal(db: Any, user_id: Any, payload: GoalCreateRequest) -> GoalResponse:
    now = utc_now()
    status = "Completed" if payload.progress_percentage == 100 else payload.status
    progress = 100 if status == "Completed" else payload.progress_percentage

    doc: Dict[str, Any] = {
        "user_id": user_id,
        "title": payload.title,
        "description": payload.description or "",
        "category": payload.category,
        "start_date": payload.start_date.isoformat(),
        "target_date": payload.target_date.isoformat(),
        "progress_percentage": progress,
        "status": status,
        "created_at": now,
        "updated_at": now,
    }
    res = db[GOALS_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_goal(doc)


def list_goals(db: Any, user_id: Any) -> List[GoalResponse]:
    docs = list(db[GOALS_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: (d.get("status") == "Completed", d.get("target_date", "")))
    return [serialize_goal(d) for d in docs]


def get_goal(db: Any, user_id: Any, goal_id: str) -> GoalResponse:
    return serialize_goal(_get_owned_goal(db, user_id, goal_id))


def update_goal(db: Any, user_id: Any, goal_id: str, payload: GoalUpdateRequest) -> GoalResponse:
    existing = _get_owned_goal(db, user_id, goal_id)
    fields = payload.model_dump(exclude_unset=True)
    updates: Dict[str, Any] = {}

    for key in ("title", "description", "category", "progress_percentage", "status"):
        if key in fields and fields[key] is not None:
            updates[key] = fields[key]

    final_start = fields.get("start_date") or date.fromisoformat(str(existing["start_date"]))
    final_target = fields.get("target_date") or date.fromisoformat(str(existing["target_date"]))
    if final_target < final_start:
        raise AppError(
            "target_date must be on or after start_date.",
            status_code=422,
            error_code="invalid_date_range",
        )
    if "start_date" in fields and fields["start_date"] is not None:
        updates["start_date"] = final_start.isoformat()
    if "target_date" in fields and fields["target_date"] is not None:
        updates["target_date"] = final_target.isoformat()

    if updates.get("progress_percentage") == 100:
        updates["status"] = "Completed"
    elif updates.get("status") == "Completed":
        updates["progress_percentage"] = 100

    if not updates:
        return serialize_goal(existing)

    updates["updated_at"] = utc_now()
    db[GOALS_COLLECTION].update_one(
        {"_id": existing["_id"], "user_id": user_id},
        {"$set": updates},
    )
    return serialize_goal(_get_owned_goal(db, user_id, goal_id))


def delete_goal(db: Any, user_id: Any, goal_id: str) -> None:
    existing = _get_owned_goal(db, user_id, goal_id)
    milestone_collection = db[GOAL_MILESTONES_COLLECTION]
    if hasattr(milestone_collection, "delete_many"):
        milestone_collection.delete_many({"user_id": user_id, "goal_id": goal_id})
    db[GOALS_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def _serialize_milestone(doc: Dict[str, Any]) -> GoalMilestoneResponse:
    return GoalMilestoneResponse(
        id=str(doc["_id"]),
        user_id=str(doc["user_id"]),
        goal_id=str(doc["goal_id"]),
        title=doc["title"],
        description=doc.get("description", ""),
        target_date=str(doc["target_date"]),
        progress_percentage=int(doc.get("progress_percentage", 0)),
        status="Completed" if int(doc.get("progress_percentage", 0)) == 100 else "Active",
        created_at=to_utc_iso(doc.get("created_at")) or "",
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def create_milestone(db: Any, user_id: Any, payload: GoalMilestoneCreateRequest) -> GoalMilestoneResponse:
    _get_owned_goal(db, user_id, payload.goal_id)
    now = utc_now()
    progress = 100 if payload.progress_percentage == 100 else payload.progress_percentage
    doc = {
        "user_id": user_id,
        "goal_id": payload.goal_id,
        "title": payload.title,
        "description": payload.description,
        "target_date": payload.target_date.isoformat(),
        "progress_percentage": progress,
        "created_at": now,
        "updated_at": now,
    }
    res = db[GOAL_MILESTONES_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return _serialize_milestone(doc)


def list_milestones(db: Any, user_id: Any, goal_id: Optional[str] = None) -> List[GoalMilestoneResponse]:
    query: Dict[str, Any] = {"user_id": user_id}
    if goal_id:
        _get_owned_goal(db, user_id, goal_id)
        query["goal_id"] = goal_id
    docs = list(db[GOAL_MILESTONES_COLLECTION].find(query))
    docs.sort(key=lambda d: d.get("target_date", ""))
    return [_serialize_milestone(d) for d in docs]


def update_milestone(db: Any, user_id: Any, milestone_id: str, payload: GoalMilestoneUpdateRequest) -> GoalMilestoneResponse:
    try:
        oid = parse_object_id(milestone_id)
    except ValueError as exc:
        raise AppError("Invalid milestone identifier.", status_code=400, error_code="invalid_id") from exc
    existing = db[GOAL_MILESTONES_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if existing is None:
        raise NotFoundError("Milestone not found.")
    updates = payload.model_dump(exclude_unset=True)
    if "target_date" in updates:
        updates["target_date"] = updates["target_date"].isoformat()
    if updates:
        updates["updated_at"] = utc_now()
        db[GOAL_MILESTONES_COLLECTION].update_one({"_id": oid, "user_id": user_id}, {"$set": updates})
    return _serialize_milestone(db[GOAL_MILESTONES_COLLECTION].find_one({"_id": oid, "user_id": user_id}))


def delete_milestone(db: Any, user_id: Any, milestone_id: str) -> None:
    try:
        oid = parse_object_id(milestone_id)
    except ValueError as exc:
        raise AppError("Invalid milestone identifier.", status_code=400, error_code="invalid_id") from exc
    existing = db[GOAL_MILESTONES_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if existing is None:
        raise NotFoundError("Milestone not found.")
    db[GOAL_MILESTONES_COLLECTION].delete_one({"_id": oid, "user_id": user_id})
