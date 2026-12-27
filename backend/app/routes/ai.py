from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.dependencies import get_current_user, get_db
from app.schemas.ai import (
    AIChatRequest,
    AIChatResponse,
    AIRecommendationsResponse,
    AIStatusResponse,
    StructuredCommand,
)
from app.services import ai_service
from app.utils.exceptions import AppError

router = APIRouter(prefix="/ai", tags=["AI Assistant"])


@router.get("/status", response_model=AIStatusResponse)
def ai_status(settings: Settings = Depends(get_settings)) -> AIStatusResponse:
    return ai_service.get_ai_status(settings)


@router.post("/parse-command", response_model=StructuredCommand)
def parse_command(
    payload: AIChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> StructuredCommand:
    parsed, _source, _fallback, _warning = ai_service.parse_command(
        message=payload.message,
        settings=settings,
        previous_command=payload.previous_command,
    )
    if parsed.intent == "create_study_plan" and current_user.get("persona") != "student":
        raise AppError(
            "Study planning is available only to student profiles.",
            status_code=403,
            error_code="student_profile_required",
        )
    return parsed


@router.post("/chat", response_model=AIChatResponse)
def ai_chat(
    payload: AIChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AIChatResponse:
    return ai_service.handle_ai_chat(
        db=db,
        current_user=current_user,
        payload=payload,
        settings=settings,
    )


@router.post("/recommendations", response_model=AIRecommendationsResponse)
def ai_recommendations(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AIRecommendationsResponse:
    return ai_service.get_recommendations(
        db=db,
        current_user=current_user,
        settings=settings,
    )
