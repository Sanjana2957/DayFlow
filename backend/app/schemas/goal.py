from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

GoalStatus = Literal["Active", "Completed", "Paused"]


class GoalMilestoneCreateRequest(BaseModel):
    goal_id: str
    title: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=1000)
    target_date: date
    progress_percentage: int = Field(default=0, ge=0, le=100)


class GoalMilestoneUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1000)
    target_date: Optional[date] = None
    progress_percentage: Optional[int] = Field(default=None, ge=0, le=100)


class GoalMilestoneResponse(BaseModel):
    id: str
    user_id: str
    goal_id: str
    title: str
    description: str = ""
    target_date: str
    progress_percentage: int
    status: Literal["Active", "Completed"]
    created_at: str
    updated_at: Optional[str] = None


class GoalCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=160)
    description: Optional[str] = Field(default="", max_length=1500)
    category: str = Field(default="Personal", min_length=1, max_length=60)
    start_date: date
    target_date: date
    progress_percentage: int = Field(default=0, ge=0, le=100)
    status: GoalStatus = "Active"

    @field_validator("title", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @model_validator(mode="after")
    def validate_dates(self) -> "GoalCreateRequest":
        if self.target_date < self.start_date:
            raise ValueError("target_date must be on or after start_date.")
        return self


class GoalUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=1500)
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    start_date: Optional[date] = None
    target_date: Optional[date] = None
    progress_percentage: Optional[int] = Field(default=None, ge=0, le=100)
    status: Optional[GoalStatus] = None

    @field_validator("title", "category")
    @classmethod
    def strip_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class GoalResponse(BaseModel):
    id: str
    user_id: str
    title: str
    description: str = ""
    category: str
    start_date: str
    target_date: str
    progress_percentage: int
    status: GoalStatus
    created_at: str
    updated_at: Optional[str] = None
