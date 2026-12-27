from typing import Any, Dict

from fastapi import APIRouter, Depends, Query, Response, status

from app.config import Settings, get_settings
from app.dependencies import get_current_user, get_db
from app.schemas.notification import NotificationCreateRequest, NotificationListResponse, NotificationResponse
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.post("", response_model=NotificationResponse, status_code=status.HTTP_201_CREATED)
def create_notification(payload: NotificationCreateRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return notification_service.create_notification(db, current_user["_id"], payload)


@router.get("", response_model=NotificationListResponse)
def list_notifications(unread_only: bool = Query(default=False), current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return notification_service.list_notifications(db, current_user["_id"], unread_only)


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(notification_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return notification_service.mark_read(db, current_user["_id"], notification_id)


@router.post("/read-all")
def mark_all_read(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return notification_service.mark_all_read(db, current_user["_id"])


@router.delete("/{notification_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_notification(notification_id: str, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    notification_service.delete_notification(db, current_user["_id"], notification_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/generate-reminders")
def generate_reminders(current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return notification_service.generate_reminders(db, current_user["_id"])


@router.post("/generate-recommendations")
def generate_recommendations(
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    return notification_service.generate_recommendation_notifications(
        db, current_user, settings
    )
