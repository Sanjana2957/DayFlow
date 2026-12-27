from typing import Any, Dict

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from app.config import Settings, get_settings
from app.database.collections import USERS_COLLECTION
from app.database.mongodb import mongodb_manager
from app.utils.exceptions import AppError, DatabaseUnavailableError, UnauthorizedError
from app.utils.object_id import parse_object_id
from app.utils.security import decode_access_token

bearer_scheme = HTTPBearer(auto_error=False)


def get_db() -> Any:
    """Return the active MongoDB database instance or raise 503."""
    if not mongodb_manager.connected or mongodb_manager.db is None:
        raise DatabaseUnavailableError(
            "Database is currently unavailable. Please configure MONGODB_URI and retry."
        )
    return mongodb_manager.db


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> Dict[str, Any]:
    """Resolve and verify the currently authenticated user from a Bearer JWT."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise UnauthorizedError("Authentication token is missing.")

    try:
        payload = decode_access_token(credentials.credentials, settings)
    except InvalidTokenError as exc:
        raise UnauthorizedError("Invalid or expired authentication token.") from exc

    user_id_raw = payload.get("sub")
    if not user_id_raw or payload.get("type") != "access":
        raise UnauthorizedError("Invalid authentication token payload.")

    try:
        user_oid = parse_object_id(user_id_raw)
    except ValueError as exc:
        raise UnauthorizedError("Invalid user identifier in token.") from exc

    user_doc = db[USERS_COLLECTION].find_one({"_id": user_oid})
    if user_doc is None or not user_doc.get("is_active", True):
        raise UnauthorizedError("User account not found or inactive.")

    return user_doc


def require_student(
    current_user: Dict[str, Any] = Depends(get_current_user),
) -> Dict[str, Any]:
    """Allow academic planning endpoints only for student profiles."""
    if current_user.get("persona") != "student":
        raise AppError(
            "Study planning is available only to student profiles.",
            status_code=403,
            error_code="student_profile_required",
        )
    return current_user
