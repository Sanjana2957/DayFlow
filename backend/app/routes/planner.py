from datetime import date, datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, status

from app.dependencies import get_current_user, get_db
from app.schemas.planner import (
    ApproveScheduleRequest,
    PlannerGenerateRequest,
    ScheduleHistoryEntry,
    ScheduleResponse,
    ValidateScheduleRequest,
    ValidateScheduleResponse,
    WeeklyScheduleResponse,
)
from app.services import planner_service

router = APIRouter(prefix="/planner", tags=["Planner & Scheduler"])


@router.post("/generate", response_model=ScheduleResponse)
def generate_schedule(
    payload: PlannerGenerateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> ScheduleResponse:
    return planner_service.generate_schedule_preview(db=db, current_user=current_user, payload=payload)


@router.post(
    "/approve",
    response_model=ScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def approve_schedule(
    payload: ApproveScheduleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> ScheduleResponse:
    return planner_service.approve_and_save_schedule(db=db, current_user=current_user, payload=payload)


@router.post("/validate", response_model=ValidateScheduleResponse)
def validate_schedule(
    payload: ValidateScheduleRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> ValidateScheduleResponse:
    return planner_service.validate_schedule_items(db=db, current_user=current_user, payload=payload)


@router.get("/daily", response_model=Optional[ScheduleResponse])
def get_daily_schedule(
    schedule_date: Optional[date] = Query(default=None, alias="date"),
    version: Optional[int] = Query(default=None, ge=1),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Optional[ScheduleResponse]:
    target = schedule_date or datetime.now(timezone.utc).date()
    return planner_service.get_daily_schedule(
        db=db, user_id=current_user["_id"], schedule_date=target, version=version
    )


@router.get("/weekly", response_model=WeeklyScheduleResponse)
def get_weekly_schedule(
    start_date: Optional[date] = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> WeeklyScheduleResponse:
    start = start_date or datetime.now(timezone.utc).date()
    return planner_service.get_weekly_schedule(db=db, user_id=current_user["_id"], start_date=start)


@router.get("/history", response_model=List[ScheduleHistoryEntry])
def get_schedule_history(
    schedule_date: Optional[date] = Query(default=None, alias="date"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[ScheduleHistoryEntry]:
    target = schedule_date or datetime.now(timezone.utc).date()
    return planner_service.get_schedule_history(
        db=db, user_id=current_user["_id"], schedule_date=target
    )
