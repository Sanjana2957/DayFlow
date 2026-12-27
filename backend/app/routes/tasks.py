from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Response, status

from app.dependencies import get_current_user, get_db
from app.schemas.task import (
    TaskCreateRequest,
    TaskPostponeRequest,
    TaskResponse,
    TaskStatsResponse,
    TaskUpdateRequest,
)
from app.services import task_service

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.create_task(db=db, user_id=current_user["_id"], payload=payload)


@router.get("", response_model=List[TaskResponse])
def list_tasks(
    search: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    sort_by: str = Query(default="created_at", pattern="^(created_at|deadline|priority|title)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[TaskResponse]:
    return task_service.list_tasks(
        db=db,
        user_id=current_user["_id"],
        search=search,
        category=category,
        priority=priority,
        status=status_filter,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get("/stats", response_model=TaskStatsResponse)
def get_task_stats(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskStatsResponse:
    return task_service.get_task_stats(db=db, user_id=current_user["_id"])


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.get_task(db=db, user_id=current_user["_id"], task_id=task_id)


@router.put("/{task_id}", response_model=TaskResponse)
def replace_task(
    task_id: str,
    payload: TaskUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.update_task(
        db=db, user_id=current_user["_id"], task_id=task_id, payload=payload
    )


@router.patch("/{task_id}", response_model=TaskResponse)
def patch_task(
    task_id: str,
    payload: TaskUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.update_task(
        db=db, user_id=current_user["_id"], task_id=task_id, payload=payload
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Response:
    task_service.delete_task(db=db, user_id=current_user["_id"], task_id=task_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/{task_id}/complete", response_model=TaskResponse)
def complete_task(
    task_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.complete_task(db=db, user_id=current_user["_id"], task_id=task_id)


@router.patch("/{task_id}/postpone", response_model=TaskResponse)
def postpone_task(
    task_id: str,
    payload: TaskPostponeRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> TaskResponse:
    return task_service.postpone_task(
        db=db, user_id=current_user["_id"], task_id=task_id, payload=payload
    )
