import logging
from typing import Any, Dict

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.config import Settings
from app.database.collections import (
    CATEGORIES_COLLECTION,
    DEFAULT_CATEGORIES,
    USER_PREFERENCES_COLLECTION,
    USERS_COLLECTION,
)
from app.models.user import serialize_user
from app.monitoring.metrics import AUTH_EVENTS_TOTAL
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import DEFAULT_PREFERRED_CATEGORIES, NotificationPreferences
from app.utils.exceptions import ConflictError, UnauthorizedError
from app.utils.security import create_access_token, hash_password, verify_password
from app.utils.time_utils import utc_now

logger = logging.getLogger(__name__)


def _seed_user_defaults(db: Any, user_id: Any, default_timezone: str) -> None:
    """Create default preferences and default categories for a newly registered user."""
    now = utc_now()
    preferences_doc: Dict[str, Any] = {
        "user_id": user_id,
        "timezone": default_timezone,
        "wake_up_time": "07:00",
        "sleep_time": "23:00",
        "daily_work_hours": 8.0,
        "preferred_break_duration_minutes": 15,
        "notification_preferences": NotificationPreferences().model_dump(),
        "preferred_categories": list(DEFAULT_PREFERRED_CATEGORIES),
        "created_at": now,
        "updated_at": now,
    }
    db[USER_PREFERENCES_COLLECTION].insert_one(preferences_doc)

    category_docs = [
        {
            "user_id": user_id,
            "name": cat["name"],
            "color": cat["color"],
            "is_default": cat["is_default"],
            "created_at": now,
            "updated_at": now,
        }
        for cat in DEFAULT_CATEGORIES
    ]
    if category_docs:
        db[CATEGORIES_COLLECTION].insert_many(category_docs)


def register_user(db: Any, payload: RegisterRequest, settings: Settings) -> TokenResponse:
    """Register a new user, hash password, seed defaults, and issue a JWT."""
    users_col = db[USERS_COLLECTION]
    existing = users_col.find_one({"email": payload.email})
    if existing is not None:
        AUTH_EVENTS_TOTAL.labels(action="register", outcome="conflict").inc()
        raise ConflictError("An account with this email already exists.")

    now = utc_now()
    user_doc: Dict[str, Any] = {
        "full_name": payload.full_name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "persona": payload.persona,
        "timezone": settings.default_timezone,
        "is_active": True,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = users_col.insert_one(user_doc)
    except DuplicateKeyError as exc:
        AUTH_EVENTS_TOTAL.labels(action="register", outcome="conflict").inc()
        raise ConflictError("An account with this email already exists.") from exc
    except PyMongoError:
        AUTH_EVENTS_TOTAL.labels(action="register", outcome="failure").inc()
        raise

    user_doc["_id"] = result.inserted_id
    _seed_user_defaults(db, result.inserted_id, settings.default_timezone)

    token, expires_in = create_access_token(
        subject=str(result.inserted_id),
        settings=settings,
    )
    AUTH_EVENTS_TOTAL.labels(action="register", outcome="success").inc()
    logger.info("New user registered: id=%s", str(result.inserted_id))

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=serialize_user(user_doc),
    )


def authenticate_user(db: Any, payload: LoginRequest, settings: Settings) -> TokenResponse:
    """Verify credentials and return a JWT access token."""
    user_doc = db[USERS_COLLECTION].find_one({"email": payload.email})
    if user_doc is None or not verify_password(payload.password, user_doc.get("password_hash", "")):
        AUTH_EVENTS_TOTAL.labels(action="login", outcome="failure").inc()
        raise UnauthorizedError("Invalid email or password.")

    if not user_doc.get("is_active", True):
        AUTH_EVENTS_TOTAL.labels(action="login", outcome="inactive").inc()
        raise UnauthorizedError("This account is inactive.")

    token, expires_in = create_access_token(
        subject=str(user_doc["_id"]),
        settings=settings,
    )
    AUTH_EVENTS_TOTAL.labels(action="login", outcome="success").inc()
    logger.info("User logged in: id=%s", str(user_doc["_id"]))

    return TokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=serialize_user(user_doc),
    )
