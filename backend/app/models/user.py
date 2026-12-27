from typing import Any, Dict

from app.schemas.auth import UserResponse, normalize_persona
from app.utils.time_utils import to_utc_iso


def serialize_user(user_doc: Dict[str, Any]) -> UserResponse:
    """Convert a MongoDB user document to a safe API response without password_hash."""
    return UserResponse(
        id=str(user_doc["_id"]),
        full_name=user_doc["full_name"],
        email=user_doc["email"],
        persona=normalize_persona(user_doc.get("persona")),
        timezone=user_doc.get("timezone", "UTC"),
        is_active=user_doc.get("is_active", True),
        created_at=to_utc_iso(user_doc.get("created_at")) or "",
        updated_at=to_utc_iso(user_doc.get("updated_at")),
    )
