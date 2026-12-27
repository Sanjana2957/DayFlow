from typing import Any, Dict, List, Optional
from datetime import datetime

from app.database.collections import ROUTINES_COLLECTION, HABIT_RECORDS_COLLECTION
from app.schemas.routine import RoutineCreateRequest, RoutineResponse, RoutineUpdateRequest
from app.schemas.routine import HabitRecordRequest, HabitRecordResponse
from app.utils.exceptions import AppError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now


def serialize_routine(doc: Dict[str, Any]) -> RoutineResponse:
    return RoutineResponse(
        id=str(doc["_id"]),
        user_id=str(doc["user_id"]),
        name=doc["name"],
        start_time=doc["start_time"],
        end_time=doc["end_time"],
        recurrence_days=list(doc.get("recurrence_days", [])),
        category=doc.get("category", "Personal"),
        is_active=bool(doc.get("is_active", True)),
        created_at=to_utc_iso(doc.get("created_at")) or "",
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def _get_owned_routine(db: Any, user_id: Any, routine_id: str) -> Dict[str, Any]:
    try:
        oid = parse_object_id(routine_id)
    except ValueError as exc:
        raise AppError("Invalid routine identifier.", status_code=400, error_code="invalid_id") from exc

    doc = db[ROUTINES_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Routine not found.")
    return doc


def create_routine(db: Any, user_id: Any, payload: RoutineCreateRequest) -> RoutineResponse:
    now = utc_now()
    doc: Dict[str, Any] = {
        "user_id": user_id,
        "name": payload.name,
        "start_time": payload.start_time,
        "end_time": payload.end_time,
        "recurrence_days": list(payload.recurrence_days),
        "category": payload.category,
        "is_active": payload.is_active,
        "created_at": now,
        "updated_at": now,
    }
    res = db[ROUTINES_COLLECTION].insert_one(doc)
    doc["_id"] = res.inserted_id
    return serialize_routine(doc)


def list_routines(db: Any, user_id: Any) -> List[RoutineResponse]:
    docs = list(db[ROUTINES_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: (not d.get("is_active", True), d.get("start_time", "")))
    return [serialize_routine(d) for d in docs]


def get_routine(db: Any, user_id: Any, routine_id: str) -> RoutineResponse:
    return serialize_routine(_get_owned_routine(db, user_id, routine_id))


def update_routine(
    db: Any, user_id: Any, routine_id: str, payload: RoutineUpdateRequest
) -> RoutineResponse:
    existing = _get_owned_routine(db, user_id, routine_id)
    fields = payload.model_dump(exclude_unset=True)
    updates: Dict[str, Any] = {}

    for key in ("name", "start_time", "end_time", "recurrence_days", "category", "is_active"):
        if key in fields and fields[key] is not None:
            updates[key] = fields[key]

    final_start = updates.get("start_time", existing["start_time"])
    final_end = updates.get("end_time", existing["end_time"])
    if final_end <= final_start:
        raise AppError(
            "end_time must be later than start_time.",
            status_code=422,
            error_code="invalid_time_range",
        )

    if not updates:
        return serialize_routine(existing)

    updates["updated_at"] = utc_now()
    db[ROUTINES_COLLECTION].update_one(
        {"_id": existing["_id"], "user_id": user_id},
        {"$set": updates},
    )
    return serialize_routine(_get_owned_routine(db, user_id, routine_id))


def delete_routine(db: Any, user_id: Any, routine_id: str) -> None:
    existing = _get_owned_routine(db, user_id, routine_id)
    habit_collection = db[HABIT_RECORDS_COLLECTION]
    if hasattr(habit_collection, "delete_many"):
        habit_collection.delete_many({"user_id": user_id, "routine_id": routine_id})
    db[ROUTINES_COLLECTION].delete_one({"_id": existing["_id"], "user_id": user_id})


def set_habit_record(db: Any, user_id: Any, payload: HabitRecordRequest) -> HabitRecordResponse:
    _get_owned_routine(db, user_id, payload.routine_id)
    try:
        datetime.strptime(payload.record_date, "%Y-%m-%d")
    except ValueError as exc:
        raise AppError("record_date must use YYYY-MM-DD.", status_code=422, error_code="invalid_date") from exc
    now = utc_now()
    collection = db[HABIT_RECORDS_COLLECTION]
    existing = collection.find_one({"user_id": user_id, "routine_id": payload.routine_id, "record_date": payload.record_date})
    if existing:
        collection.update_one(
            {"_id": existing["_id"], "user_id": user_id},
            {"$set": {"completed": payload.completed, "note": payload.note, "updated_at": now}},
        )
        existing = collection.find_one({"_id": existing["_id"]})
    else:
        doc = {
            "user_id": user_id,
            "routine_id": payload.routine_id,
            "record_date": payload.record_date,
            "completed": payload.completed,
            "note": payload.note,
            "created_at": now,
            "updated_at": now,
        }
        res = collection.insert_one(doc)
        existing = dict(doc)
        existing["_id"] = res.inserted_id
    return HabitRecordResponse(
        id=str(existing["_id"]),
        user_id=str(existing["user_id"]),
        routine_id=str(existing["routine_id"]),
        record_date=str(existing["record_date"]),
        completed=bool(existing.get("completed", False)),
        note=str(existing.get("note", "")),
        created_at=to_utc_iso(existing.get("created_at")) or "",
    )


def list_habit_records(db: Any, user_id: Any, routine_id: Optional[str] = None) -> List[HabitRecordResponse]:
    query: Dict[str, Any] = {"user_id": user_id}
    if routine_id:
        _get_owned_routine(db, user_id, routine_id)
        query["routine_id"] = routine_id
    docs = list(db[HABIT_RECORDS_COLLECTION].find(query))
    docs.sort(key=lambda d: d.get("record_date", ""), reverse=True)
    return [
        HabitRecordResponse(
            id=str(d["_id"]), user_id=str(d["user_id"]), routine_id=str(d["routine_id"]),
            record_date=str(d["record_date"]), completed=bool(d.get("completed", False)),
            note=str(d.get("note", "")), created_at=to_utc_iso(d.get("created_at")) or "",
        )
        for d in docs
    ]
