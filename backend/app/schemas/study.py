from datetime import date
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

Priority = Literal["Critical", "High", "Medium", "Low"]
Difficulty = Literal["Easy", "Medium", "Hard", "Very Hard"]
TopicStatus = Literal["Pending", "In Progress", "Completed", "Needs Review"]
SessionStatus = Literal["Scheduled", "Completed", "Missed", "Cancelled"]


class SubjectCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1500)
    color: str = Field(default="#4F46E5", max_length=20)
    difficulty: Difficulty = "Medium"
    confidence: int = Field(default=50, ge=0, le=100)
    priority: Priority = "Medium"

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.strip().split())
        if not value:
            raise ValueError("Subject name cannot be empty.")
        return value


class SubjectUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=1500)
    color: Optional[str] = Field(default=None, max_length=20)
    difficulty: Optional[Difficulty] = None
    confidence: Optional[int] = Field(default=None, ge=0, le=100)
    priority: Optional[Priority] = None


class SubjectResponse(BaseModel):
    id: str
    user_id: str
    name: str
    description: str = ""
    color: str = "#4F46E5"
    difficulty: Difficulty
    confidence: int
    priority: Priority
    created_at: str
    updated_at: Optional[str] = None


class TopicCreateRequest(BaseModel):
    subject_id: str
    chapter: str = Field(default="", max_length=160)
    title: str = Field(..., min_length=1, max_length=180)
    description: str = Field(default="", max_length=1500)
    priority: Priority = "Medium"
    difficulty: Difficulty = "Medium"
    estimated_duration_minutes: int = Field(default=45, ge=5, le=1440)
    target_date: Optional[date] = None
    status: TopicStatus = "Pending"
    progress: int = Field(default=0, ge=0, le=100)
    confidence: int = Field(default=50, ge=0, le=100)
    needs_review: bool = False


class TopicUpdateRequest(BaseModel):
    subject_id: Optional[str] = None
    chapter: Optional[str] = Field(default=None, max_length=160)
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    description: Optional[str] = Field(default=None, max_length=1500)
    priority: Optional[Priority] = None
    difficulty: Optional[Difficulty] = None
    estimated_duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    target_date: Optional[date] = None
    status: Optional[TopicStatus] = None
    progress: Optional[int] = Field(default=None, ge=0, le=100)
    confidence: Optional[int] = Field(default=None, ge=0, le=100)
    needs_review: Optional[bool] = None


class TopicResponse(BaseModel):
    id: str
    user_id: str
    subject_id: str
    chapter: str = ""
    title: str
    description: str = ""
    priority: Priority
    difficulty: Difficulty
    estimated_duration_minutes: int
    target_date: Optional[str] = None
    status: TopicStatus
    progress: int
    confidence: int
    needs_review: bool
    completed_at: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None


class ExaminationCreateRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=180)
    description: str = Field(default="", max_length=1500)
    exam_date: date
    subject_ids: List[str] = Field(default_factory=list)


class ExaminationUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=180)
    description: Optional[str] = Field(default=None, max_length=1500)
    exam_date: Optional[date] = None
    subject_ids: Optional[List[str]] = None


class ExaminationResponse(BaseModel):
    id: str
    user_id: str
    title: str
    description: str = ""
    exam_date: str
    subject_ids: List[str]
    created_at: str
    updated_at: Optional[str] = None


class StudySessionCreateRequest(BaseModel):
    topic_id: str
    scheduled_date: date
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: SessionStatus = "Scheduled"
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)


class StudySessionUpdateRequest(BaseModel):
    scheduled_date: Optional[date] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: Optional[SessionStatus] = None
    duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)


class StudySessionResponse(BaseModel):
    id: str
    user_id: str
    topic_id: str
    scheduled_date: str
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    status: SessionStatus
    duration_minutes: int
    source: str = "manual"
    created_at: str
    updated_at: Optional[str] = None


class RevisionCreateRequest(BaseModel):
    topic_id: str
    scheduled_date: date
    interval_days: int = Field(default=1, ge=1, le=365)
    confidence: int = Field(default=50, ge=0, le=100)
    understanding: int = Field(default=50, ge=0, le=100)
    status: Literal["Scheduled", "Completed", "Missed", "Cancelled"] = "Scheduled"


class RevisionUpdateRequest(BaseModel):
    scheduled_date: Optional[date] = None
    interval_days: Optional[int] = Field(default=None, ge=1, le=365)
    confidence: Optional[int] = Field(default=None, ge=0, le=100)
    understanding: Optional[int] = Field(default=None, ge=0, le=100)
    status: Optional[Literal["Scheduled", "Completed", "Missed", "Cancelled"]] = None


class RevisionResponse(BaseModel):
    id: str
    user_id: str
    topic_id: str
    scheduled_date: str
    interval_days: int
    confidence: int
    understanding: int
    status: str
    completed_at: Optional[str] = None
    created_at: str
    updated_at: Optional[str] = None


class StudySchedulePreviewRequest(BaseModel):
    start_date: date
    end_date: date
    exam_id: Optional[str] = None
    subject_name: Optional[str] = Field(default=None, max_length=180)
    max_minutes_per_day: int = Field(default=180, ge=30, le=720)

    @model_validator(mode="after")
    def validate_range(self) -> "StudySchedulePreviewRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("Study schedule range cannot exceed 366 days.")
        return self


class StudyScheduleApplyRequest(BaseModel):
    preview_token: str = Field(..., min_length=1, max_length=200)
    items: List[StudySessionCreateRequest] = Field(default_factory=list)
