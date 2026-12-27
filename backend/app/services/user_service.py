from typing import Any, Dict

from app.config import Settings
from app.database.collections import USER_PREFERENCES_COLLECTION, USERS_COLLECTION
from app.models.user import serialize_user
from app.schemas.auth import UserResponse
from app.schemas.user import (
    DEFAULT_PREFERRED_CATEGORIES,
    NotificationPreferences,
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    UserProfileUpdateRequest,
)
from app.utils.exceptions import NotFoundError
from app.utils.time_utils import to_utc_iso, utc_now


def _default_preferences_doc(user_id: Any, timezone: str) -> Dict[str, Any]:
    now = utc_now()
    return {
        "user_id": user_id,
        "timezone": timezone,
        "wake_up_time": "07:00",
        "sleep_time": "23:00",
        "daily_work_hours": 8.0,
        "preferred_break_duration_minutes": 15,
        "notification_preferences": NotificationPreferences().model_dump(),
        "preferred_categories": list(DEFAULT_PREFERRED_CATEGORIES),
        "created_at": now,
        "updated_at": now,
    }


def _serialize_preferences(doc: Dict[str, Any]) -> UserPreferencesResponse:
    return UserPreferencesResponse(
        user_id=str(doc["user_id"]),
        timezone=doc.get("timezone", "UTC"),
        wake_up_time=doc.get("wake_up_time", "07:00"),
        sleep_time=doc.get("sleep_time", "23:00"),
        daily_work_hours=float(doc.get("daily_work_hours", 8.0)),
        preferred_break_duration_minutes=int(doc.get("preferred_break_duration_minutes", 15)),
        notification_preferences=NotificationPreferences(
            **(doc.get("notification_preferences") or {})
        ),
        preferred_categories=list(
            doc.get("preferred_categories") or DEFAULT_PREFERRED_CATEGORIES
        ),
        updated_at=to_utc_iso(doc.get("updated_at")),
    )


def update_user_profile(
    db: Any,
    current_user: Dict[str, Any],
    payload: UserProfileUpdateRequest,
) -> UserResponse:
    """Update allowed profile fields strictly for the authenticated user."""
    updates: Dict[str, Any] = {}
    if payload.full_name is not None:
        updates["full_name"] = payload.full_name
    if payload.persona is not None:
        updates["persona"] = payload.persona
    if payload.timezone is not None:
        updates["timezone"] = payload.timezone

    if not updates:
        return serialize_user(current_user)

    updates["updated_at"] = utc_now()
    db[USERS_COLLECTION].update_one(
        {"_id": current_user["_id"]},
        {"$set": updates},
    )

    if "timezone" in updates:
        db[USER_PREFERENCES_COLLECTION].update_one(
            {"user_id": current_user["_id"]},
            {"$set": {"timezone": updates["timezone"], "updated_at": updates["updated_at"]}},
        )

    updated_doc = db[USERS_COLLECTION].find_one({"_id": current_user["_id"]})
    if updated_doc is None:
        raise NotFoundError("User profile not found.")
    return serialize_user(updated_doc)


def get_user_preferences(
    db: Any,
    current_user: Dict[str, Any],
    settings: Settings,
) -> UserPreferencesResponse:
    """Fetch preferences for the authenticated user, creating defaults if missing."""
    pref_col = db[USER_PREFERENCES_COLLECTION]
    doc = pref_col.find_one({"user_id": current_user["_id"]})
    if doc is None:
        doc = _default_preferences_doc(
            current_user["_id"],
            current_user.get("timezone", settings.default_timezone),
        )
        pref_col.insert_one(doc)
    return _serialize_preferences(doc)


def update_user_preferences(
    db: Any,
    current_user: Dict[str, Any],
    payload: UserPreferencesUpdateRequest,
    settings: Settings,
) -> UserPreferencesResponse:
    """Update preferences strictly for the authenticated user."""
    pref_col = db[USER_PREFERENCES_COLLECTION]
    existing = pref_col.find_one({"user_id": current_user["_id"]})
    if existing is None:
        existing = _default_preferences_doc(
            current_user["_id"],
            current_user.get("timezone", settings.default_timezone),
        )
        pref_col.insert_one(existing)

    updates: Dict[str, Any] = {}
    if payload.timezone is not None:
        updates["timezone"] = payload.timezone
    if payload.wake_up_time is not None:
        updates["wake_up_time"] = payload.wake_up_time
    if payload.sleep_time is not None:
        updates["sleep_time"] = payload.sleep_time
    if payload.daily_work_hours is not None:
        updates["daily_work_hours"] = payload.daily_work_hours
    if payload.preferred_break_duration_minutes is not None:
        updates["preferred_break_duration_minutes"] = payload.preferred_break_duration_minutes
    if payload.notification_preferences is not None:
        updates["notification_preferences"] = payload.notification_preferences.model_dump()
    if payload.preferred_categories is not None:
        updates["preferred_categories"] = payload.preferred_categories

    if not updates:
        return _serialize_preferences(existing)

    updates["updated_at"] = utc_now()
    pref_col.update_one({"user_id": current_user["_id"]}, {"$set": updates})

    if "timezone" in updates:
        db[USERS_COLLECTION].update_one(
            {"_id": current_user["_id"]},
            {"$set": {"timezone": updates["timezone"], "updated_at": updates["updated_at"]}},
        )

    updated = pref_col.find_one({"user_id": current_user["_id"]})
    if updated is None:
        raise NotFoundError("User preferences not found.")
    return _serialize_preferences(updated)
