from typing import Any, Dict

from fastapi import APIRouter, Depends, status

from app.config import Settings, get_settings
from app.dependencies import get_current_user, get_db
from app.models.user import serialize_user
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import authenticate_user, register_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: RegisterRequest,
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    return register_user(db=db, payload=payload, settings=settings)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue JWT access token",
)
def login(
    payload: LoginRequest,
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    return authenticate_user(db=db, payload=payload, settings=settings)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the currently authenticated user",
)
def get_me(current_user: Dict[str, Any] = Depends(get_current_user)) -> UserResponse:
    return serialize_user(current_user)
