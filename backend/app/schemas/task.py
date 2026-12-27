from datetime import datetime
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

TaskPriority = Literal["Critical", "High", "Medium", "Low"]
TaskStatus = Literal["Pending", "In Progress", "Completed", "Postponed", "Overdue"]


class TaskCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = Field(default="", max_length=2000)
    category: str = Field(default="Personal", min_length=1, max_length=60)
    priority: TaskPriority = "Medium"
    status: TaskStatus = "Pending"
    deadline: Optional[datetime] = None
    start_time: Optional[datetime] = None
    estimated_duration_minutes: int = Field(default=60, ge=5, le=1440)
    is_fixed: bool = False

    @field_validator("title", "category")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: Optional[str]) -> str:
        return (value or "").strip()


class TaskUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    priority: Optional[TaskPriority] = None
    status: Optional[TaskStatus] = None
    deadline: Optional[datetime] = None
    start_time: Optional[datetime] = None
    estimated_duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    actual_duration_minutes: Optional[int] = Field(default=None, ge=1, le=2880)
    is_fixed: Optional[bool] = None

    @field_validator("title", "category")
    @classmethod
    def strip_optional(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class TaskPostponeRequest(BaseModel):
    new_deadline: Optional[datetime] = None
    new_start_time: Optional[datetime] = None
    reason: Optional[str] = Field(default="", max_length=300)


class TaskResponse(BaseModel):
    id: str
    user_id: str
    title: str
    description: str = ""
    category: str
    priority: TaskPriority
    status: TaskStatus
    deadline: Optional[str] = None
    start_time: Optional[str] = None
    estimated_duration_minutes: int
    actual_duration_minutes: Optional[int] = None
    is_fixed: bool = False
    postpone_count: int = 0
    completed_at: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None


class TaskStatsResponse(BaseModel):
    total: int
    completed: int
    pending: int
    in_progress: int
    postponed: int
    overdue: int
    completion_rate: float


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=40)
    color: str = Field(default="#6366F1", pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned


class CategoryResponse(BaseModel):
    id: str
    name: str
    color: str
    is_default: bool = False
    created_at: Optional[str] = None


class CategoryStatsItem(BaseModel):
    category: str
    color: str
    total: int
    completed: int
    pending: int
    overdue: int


class CategoryListStatsResponse(BaseModel):
    items: List[CategoryStatsItem]
