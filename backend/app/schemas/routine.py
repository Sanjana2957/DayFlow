import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

Weekday = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
ALL_WEEKDAYS: List[Weekday] = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
HHMM_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class RoutineCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    start_time: str = Field(..., description="24-hour HH:MM")
    end_time: str = Field(..., description="24-hour HH:MM")
    recurrence_days: List[Weekday] = Field(default_factory=lambda: list(ALL_WEEKDAYS))
    category: str = Field(default="Personal", min_length=1, max_length=60)
    is_active: bool = True

    @field_validator("name", "category")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_hhmm(cls, value: str) -> str:
        if not HHMM_RE.match(value):
            raise ValueError("Time must be in 24-hour HH:MM format (e.g., 06:30).")
        return value

    @field_validator("recurrence_days")
    @classmethod
    def validate_days(cls, value: List[Weekday]) -> List[Weekday]:
        if not value:
            raise ValueError("Select at least one recurrence day.")
        seen = set()
        result: List[Weekday] = []
        for day in value:
            if day not in seen:
                seen.add(day)
                result.append(day)
        return result

    @model_validator(mode="after")
    def validate_time_range(self) -> "RoutineCreateRequest":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be later than start_time.")
        return self


class RoutineUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    recurrence_days: Optional[List[Weekday]] = None
    category: Optional[str] = Field(default=None, min_length=1, max_length=60)
    is_active: Optional[bool] = None

    @field_validator("name", "category")
    @classmethod
    def strip_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_hhmm_opt(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not HHMM_RE.match(value):
            raise ValueError("Time must be in 24-hour HH:MM format (e.g., 06:30).")
        return value

    @field_validator("recurrence_days")
    @classmethod
    def validate_days_opt(cls, value: Optional[List[Weekday]]) -> Optional[List[Weekday]]:
        if value is None:
            return None
        if not value:
            raise ValueError("Select at least one recurrence day.")
        return list(dict.fromkeys(value))


class RoutineResponse(BaseModel):
    id: str
    user_id: str
    name: str
    start_time: str
    end_time: str
    recurrence_days: List[Weekday]
    category: str
    is_active: bool
    created_at: str
    updated_at: Optional[str] = None


class HabitRecordRequest(BaseModel):
    routine_id: str
    record_date: str
    completed: bool = True
    note: str = Field(default="", max_length=500)


class HabitRecordResponse(BaseModel):
    id: str
    user_id: str
    routine_id: str
    record_date: str
    completed: bool
    note: str
    created_at: str
