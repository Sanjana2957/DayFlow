from datetime import date, datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

ScheduleItemType = Literal["task", "break", "appointment", "routine", "completed"]


class PlannerGenerateRequest(BaseModel):
    schedule_date: date
    override_wake_up_time: Optional[str] = None
    override_sleep_time: Optional[str] = None
    override_daily_work_hours: Optional[float] = Field(default=None, ge=0.5, le=16.0)
    override_break_minutes: Optional[int] = Field(default=None, ge=5, le=60)


class ScheduleItemSchema(BaseModel):
    item_type: ScheduleItemType
    title: str
    start_utc: str
    end_utc: str
    task_id: Optional[str] = None
    category: str = "General"
    priority: Optional[str] = None
    locked: bool = False
    explanation: str = ""


class UnscheduledItemSchema(BaseModel):
    task_id: str
    title: str
    category: str
    priority: str
    estimated_duration_minutes: int
    priority_score: float
    reason: str


class ConflictSchema(BaseModel):
    conflict_type: str
    severity: Literal["error", "warning"]
    message: str
    item_titles: List[str] = Field(default_factory=list)


class ScheduleResponse(BaseModel):
    id: Optional[str] = None
    schedule_date: str
    timezone: str
    version: Optional[int] = None
    status: Literal["preview", "approved", "archived"] = "preview"
    feasible: bool
    total_scheduled_minutes: int
    total_break_minutes: int
    available_minutes: int
    items: List[ScheduleItemSchema]
    unscheduled: List[UnscheduledItemSchema] = Field(default_factory=list)
    conflicts: List[ConflictSchema] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)
    created_at: Optional[str] = None
    approved_at: Optional[str] = None


class ApproveScheduleRequest(BaseModel):
    schedule_date: date
    timezone: str = "UTC"
    feasible: bool = True
    total_scheduled_minutes: int = 0
    total_break_minutes: int = 0
    available_minutes: int = 0
    items: List[ScheduleItemSchema]
    unscheduled: List[UnscheduledItemSchema] = Field(default_factory=list)
    conflicts: List[ConflictSchema] = Field(default_factory=list)
    summary: Dict[str, Any] = Field(default_factory=dict)


class ValidateScheduleRequest(BaseModel):
    schedule_date: date
    items: List[ScheduleItemSchema]


class ValidateScheduleResponse(BaseModel):
    valid: bool
    conflicts: List[ConflictSchema]


class WeeklyScheduleResponse(BaseModel):
    start_date: str
    end_date: str
    days: List[ScheduleResponse]


class ScheduleHistoryEntry(BaseModel):
    id: str
    schedule_date: str
    version: int
    status: str
    feasible: bool
    total_scheduled_minutes: int
    created_at: str
    approved_at: Optional[str] = None
