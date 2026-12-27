from datetime import date
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_current_user, get_db
from app.services.calendar_service import get_calendar_events

router = APIRouter(prefix="/calendar", tags=["Calendar"])


@router.get("")
def get_calendar(
    start: Optional[date] = Query(default=None),
    end: Optional[date] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Dict[str, Any]:
    return get_calendar_events(
        db=db,
        user_id=current_user["_id"],
        start_date=start,
        end_date=end,
        include_exams=current_user.get("persona") == "student",
    )
