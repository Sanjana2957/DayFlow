import re
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.auth import UserPersona, normalize_persona_input
from app.utils.time_utils import is_valid_timezone

TIME_HHMM_PATTERN = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")

DEFAULT_PREFERRED_CATEGORIES = [
    "Academic",
    "Professional",
    "Personal",
    "Health",
    "Leisure",
]


class UserProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=100)
    persona: Optional[UserPersona] = None
    timezone: Optional[str] = None

    @field_validator("persona", mode="before")
    @classmethod
    def normalize_legacy_persona(cls, value: object) -> object:
        return normalize_persona_input(value)

    @field_validator("full_name")
    @classmethod
    def clean_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters long.")
        return cleaned

    @field_validator("timezone")
    @classmethod
    def check_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not is_valid_timezone(value):
            raise ValueError(f"Invalid IANA timezone: '{value}'.")
        return value


class NotificationPreferences(BaseModel):
    enabled: bool = True
    upcoming_task_minutes_before: int = Field(default=15, ge=5, le=180)
    deadline_reminders: bool = True
    break_reminders: bool = True
    daily_summary: bool = True
    weekly_summary: bool = True
    quiet_hours_start: str = Field(default="22:00", pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    quiet_hours_end: str = Field(default="07:00", pattern=r"^([01]\d|2[0-3]):([0-5]\d)$")
    categories: List[str] = Field(default_factory=lambda: [
        "tasks", "appointments", "schedule", "goals", "habits", "exams", "study", "planner"
    ])


class UserPreferencesResponse(BaseModel):
    user_id: str
    timezone: str = "UTC"
    wake_up_time: str = "07:00"
    sleep_time: str = "23:00"
    daily_work_hours: float = Field(default=8.0, ge=0.5, le=16.0)
    preferred_break_duration_minutes: int = Field(default=15, ge=5, le=120)
    notification_preferences: NotificationPreferences = Field(
        default_factory=NotificationPreferences
    )
    preferred_categories: List[str] = Field(
        default_factory=lambda: list(DEFAULT_PREFERRED_CATEGORIES)
    )
    updated_at: Optional[str] = None


class UserPreferencesUpdateRequest(BaseModel):
    timezone: Optional[str] = None
    wake_up_time: Optional[str] = None
    sleep_time: Optional[str] = None
    daily_work_hours: Optional[float] = Field(default=None, ge=0.5, le=16.0)
    preferred_break_duration_minutes: Optional[int] = Field(default=None, ge=5, le=120)
    notification_preferences: Optional[NotificationPreferences] = None
    preferred_categories: Optional[List[str]] = None

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not is_valid_timezone(value):
            raise ValueError(f"Invalid IANA timezone: '{value}'.")
        return value

    @field_validator("wake_up_time", "sleep_time")
    @classmethod
    def validate_hhmm(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not TIME_HHMM_PATTERN.match(value):
            raise ValueError("Time must be in 24-hour HH:MM format (e.g., 07:00, 22:30).")
        return value

    @field_validator("preferred_categories")
    @classmethod
    def clean_categories(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is None:
            return None
        cleaned = [cat.strip() for cat in value if cat and cat.strip()]
        if not cleaned:
            raise ValueError("preferred_categories cannot be empty.")
        # Preserve order while deduplicating case-insensitively
        seen = set()
        result = []
        for cat in cleaned:
            key = cat.lower()
            if key not in seen:
                seen.add(key)
                result.append(cat)
        return result
