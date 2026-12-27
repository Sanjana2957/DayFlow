from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_current_user, get_db
from app.schemas.routine import RoutineCreateRequest, RoutineResponse, RoutineUpdateRequest
from app.schemas.routine import HabitRecordRequest, HabitRecordResponse
from app.services import routine_service

router = APIRouter(prefix="/routines", tags=["Routines"])


@router.post("", response_model=RoutineResponse, status_code=status.HTTP_201_CREATED)
def create_routine(
    payload: RoutineCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> RoutineResponse:
    return routine_service.create_routine(db=db, user_id=current_user["_id"], payload=payload)


@router.get("", response_model=List[RoutineResponse])
def list_routines(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[RoutineResponse]:
    return routine_service.list_routines(db=db, user_id=current_user["_id"])


@router.put("/habits/{routine_id}", response_model=HabitRecordResponse)
def set_habit_record(
    routine_id: str,
    payload: HabitRecordRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> HabitRecordResponse:
    if payload.routine_id != routine_id:
        payload.routine_id = routine_id
    return routine_service.set_habit_record(db=db, user_id=current_user["_id"], payload=payload)


@router.get("/habits", response_model=List[HabitRecordResponse])
def list_habit_records(
    routine_id: Optional[str] = None,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[HabitRecordResponse]:
    return routine_service.list_habit_records(db=db, user_id=current_user["_id"], routine_id=routine_id)


@router.get("/{routine_id}", response_model=RoutineResponse)
def get_routine(
    routine_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> RoutineResponse:
    return routine_service.get_routine(
        db=db, user_id=current_user["_id"], routine_id=routine_id
    )


@router.put("/{routine_id}", response_model=RoutineResponse)
def update_routine(
    routine_id: str,
    payload: RoutineUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> RoutineResponse:
    return routine_service.update_routine(
        db=db, user_id=current_user["_id"], routine_id=routine_id, payload=payload
    )


@router.delete("/{routine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_routine(
    routine_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Response:
    routine_service.delete_routine(db=db, user_id=current_user["_id"], routine_id=routine_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
