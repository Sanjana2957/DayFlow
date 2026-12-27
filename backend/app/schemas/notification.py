from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

NotificationCategory = Literal[
    "tasks", "appointments", "schedule", "goals", "habits", "exams", "study", "planner"
]
NotificationPriority = Literal["low", "normal", "high", "critical"]


class NotificationCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    message: str = Field(..., min_length=1, max_length=1000)
    category: NotificationCategory = "planner"
    priority: NotificationPriority = "normal"
    scheduled_for: Optional[str] = None
    dedup_key: Optional[str] = Field(default=None, max_length=200)
    metadata: Dict[str, str] = Field(default_factory=dict)


class NotificationResponse(BaseModel):
    id: str
    user_id: str
    title: str
    message: str
    category: NotificationCategory
    priority: NotificationPriority
    is_read: bool
    scheduled_for: Optional[str] = None
    created_at: str
    read_at: Optional[str] = None
    metadata: Dict[str, str] = Field(default_factory=dict)


class NotificationListResponse(BaseModel):
    items: List[NotificationResponse]
    unread_count: int
