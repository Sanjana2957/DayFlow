from typing import Any, Dict, List

from fastapi import APIRouter, Depends, Response, status

from app.dependencies import get_current_user, get_db
from app.schemas.task import (
    CategoryCreateRequest,
    CategoryListStatsResponse,
    CategoryResponse,
)
from app.services import category_service

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("", response_model=List[CategoryResponse])
def list_categories(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> List[CategoryResponse]:
    return category_service.list_categories(db=db, user_id=current_user["_id"])


@router.post("", response_model=CategoryResponse, status_code=status.HTTP_201_CREATED)
def create_category(
    payload: CategoryCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> CategoryResponse:
    return category_service.create_category(db=db, user_id=current_user["_id"], payload=payload)


@router.get("/stats", response_model=CategoryListStatsResponse)
def get_category_stats(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> CategoryListStatsResponse:
    return category_service.get_category_stats(db=db, user_id=current_user["_id"])


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> Response:
    category_service.delete_category(db=db, user_id=current_user["_id"], category_id=category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
