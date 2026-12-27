from bson import ObjectId
from bson.errors import InvalidId


def parse_object_id(value: str | ObjectId) -> ObjectId:
    """Convert a string to a valid BSON ObjectId or raise ValueError."""
    if isinstance(value, ObjectId):
        return value
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise ValueError("Invalid ObjectId format.")
    try:
        return ObjectId(value)
    except InvalidId as exc:
        raise ValueError("Invalid ObjectId format.") from exc
