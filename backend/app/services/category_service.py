from typing import Any, Dict, List

from pymongo.errors import DuplicateKeyError

from app.database.collections import CATEGORIES_COLLECTION, DEFAULT_CATEGORIES
from app.schemas.task import (
    CategoryCreateRequest,
    CategoryListStatsResponse,
    CategoryResponse,
    CategoryStatsItem,
)
from app.services.task_service import list_tasks
from app.utils.exceptions import AppError, ConflictError, NotFoundError
from app.utils.object_id import parse_object_id
from app.utils.time_utils import to_utc_iso, utc_now


def _serialize_category(doc: Dict[str, Any]) -> CategoryResponse:
    return CategoryResponse(
        id=str(doc["_id"]),
        name=doc["name"],
        color=doc.get("color", "#6366F1"),
        is_default=bool(doc.get("is_default", False)),
        created_at=to_utc_iso(doc.get("created_at")),
    )


def ensure_default_categories(db: Any, user_id: Any) -> None:
    """Seed missing default categories idempotently without duplicates."""
    col = db[CATEGORIES_COLLECTION]
    existing = {d["name"].lower() for d in col.find({"user_id": user_id})}
    now = utc_now()
    missing = [
        {
            "user_id": user_id,
            "name": cat["name"],
            "color": cat["color"],
            "is_default": True,
            "created_at": now,
            "updated_at": now,
        }
        for cat in DEFAULT_CATEGORIES
        if cat["name"].lower() not in existing
    ]
    if missing:
        col.insert_many(missing)


def list_categories(db: Any, user_id: Any) -> List[CategoryResponse]:
    ensure_default_categories(db, user_id)
    docs = list(db[CATEGORIES_COLLECTION].find({"user_id": user_id}))
    docs.sort(key=lambda d: (not d.get("is_default", False), d["name"].lower()))
    return [_serialize_category(d) for d in docs]


def create_category(db: Any, user_id: Any, payload: CategoryCreateRequest) -> CategoryResponse:
    col = db[CATEGORIES_COLLECTION]
    existing_docs = list(col.find({"user_id": user_id}))
    if any(d["name"].lower() == payload.name.lower() for d in existing_docs):
        raise ConflictError(f"Category '{payload.name}' already exists.")

    now = utc_now()
    doc = {
        "user_id": user_id,
        "name": payload.name,
        "color": payload.color.upper(),
        "is_default": False,
        "created_at": now,
        "updated_at": now,
    }
    try:
        res = col.insert_one(doc)
    except DuplicateKeyError as exc:
        raise ConflictError(f"Category '{payload.name}' already exists.") from exc
    doc["_id"] = res.inserted_id
    return _serialize_category(doc)


def delete_category(db: Any, user_id: Any, category_id: str) -> None:
    try:
        oid = parse_object_id(category_id)
    except ValueError as exc:
        raise AppError("Invalid category identifier.", status_code=400, error_code="invalid_id") from exc

    doc = db[CATEGORIES_COLLECTION].find_one({"_id": oid, "user_id": user_id})
    if doc is None:
        raise NotFoundError("Category not found.")
    if doc.get("is_default", False):
        raise AppError(
            "Default categories cannot be deleted.",
            status_code=400,
            error_code="cannot_delete_default",
        )
    db[CATEGORIES_COLLECTION].delete_one({"_id": oid, "user_id": user_id})


def get_category_stats(db: Any, user_id: Any) -> CategoryListStatsResponse:
    categories = list_categories(db, user_id)
    color_map = {c.name.lower(): c.color for c in categories}
    tasks = list_tasks(db, user_id)

    agg: Dict[str, Dict[str, Any]] = {}
    for c in categories:
        agg[c.name.lower()] = {
            "category": c.name,
            "color": c.color,
            "total": 0,
            "completed": 0,
            "pending": 0,
            "overdue": 0,
        }

    for task in tasks:
        key = task.category.lower()
        if key not in agg:
            agg[key] = {
                "category": task.category,
                "color": color_map.get(key, "#6366F1"),
                "total": 0,
                "completed": 0,
                "pending": 0,
                "overdue": 0,
            }
        entry = agg[key]
        entry["total"] += 1
        if task.status == "Completed":
            entry["completed"] += 1
        elif task.status == "Overdue":
            entry["overdue"] += 1
        else:
            entry["pending"] += 1

    return CategoryListStatsResponse(
        items=[CategoryStatsItem(**v) for v in agg.values()]
    )
