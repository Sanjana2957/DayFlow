from typing import Any, Dict

from fastapi import APIRouter, Depends, status

from app.config import Settings, get_settings
from app.dependencies import get_current_user, get_db
from app.models.user import serialize_user
from app.schemas.auth import UserResponse
from app.schemas.user import (
    UserPreferencesResponse,
    UserPreferencesUpdateRequest,
    UserProfileUpdateRequest,
)
from app.services.user_service import (
    get_user_preferences,
    update_user_preferences,
    update_user_profile,
)

router = APIRouter(prefix="/users", tags=["Users"])


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="View authenticated user's profile",
)
def get_my_profile(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    return serialize_user(current_user)


@router.put(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user's profile",
)
def update_my_profile(
    payload: UserProfileUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
) -> UserResponse:
    return update_user_profile(db=db, current_user=current_user, payload=payload)


@router.get(
    "/me/preferences",
    response_model=UserPreferencesResponse,
    status_code=status.HTTP_200_OK,
    summary="Get authenticated user's preferences",
)
def get_my_preferences(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserPreferencesResponse:
    return get_user_preferences(db=db, current_user=current_user, settings=settings)


@router.put(
    "/me/preferences",
    response_model=UserPreferencesResponse,
    status_code=status.HTTP_200_OK,
    summary="Update authenticated user's preferences",
)
def update_my_preferences(
    payload: UserPreferencesUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> UserPreferencesResponse:
    return update_user_preferences(
        db=db,
        current_user=current_user,
        payload=payload,
        settings=settings,
    )
