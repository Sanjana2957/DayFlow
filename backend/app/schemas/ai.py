import re
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.planner import ScheduleResponse
from app.schemas.task import TaskPriority, TaskUpdateRequest

AIIntentType = Literal[
    "plan_day",
    "create_task",
    "create_study_plan",
    "postpone_unfinished",
    "adjust_schedule",
    "recommendations",
    "update_task",
    "delete_task",
    "clarification",
    "unknown",
]
AssistantResponseType = Literal["conversation", "planner_action", "clarification"]
TaskCategory = Literal["Academic", "Professional", "Personal", "Health", "Leisure"]
TASK_CATEGORIES = ("Academic", "Professional", "Personal", "Health", "Leisure")
TASK_PRIORITIES = ("Critical", "High", "Medium", "Low")
AI_NORMALIZATION_PREFIX = "AI normalization:"


class ExtractedTask(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=1000)
    category: TaskCategory = "Personal"
    priority: TaskPriority = "Medium"
    estimated_duration_minutes: Optional[int] = Field(default=None, ge=5, le=1440)
    deadline: Optional[str] = None
    requested_date: Optional[str] = None
    subject_or_goal: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    is_fixed: bool = False

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if not cleaned:
            raise ValueError("Task title cannot be empty.")
        return cleaned

    @field_validator("deadline", "requested_date")
    @classmethod
    def validate_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Dates must use YYYY-MM-DD format.")
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Date is not a valid calendar date.") from exc
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def validate_datetime(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        try:
            datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Start/end times must be ISO-8601 datetime values.") from exc
        return value

    @model_validator(mode="after")
    def validate_fixed_window(self) -> "ExtractedTask":
        if self.is_fixed and (not self.start_time or not self.end_time):
            raise ValueError("Fixed appointments require both start_time and end_time.")
        if self.start_time and self.end_time:
            start = datetime.fromisoformat(self.start_time.replace("Z", "+00:00"))
            end = datetime.fromisoformat(self.end_time.replace("Z", "+00:00"))
            if end <= start:
                raise ValueError("End time must be after start time.")
        return self


class StructuredCommand(BaseModel):
    intent: AIIntentType
    summary: str = Field(..., min_length=1, max_length=500)
    proposed_action: str = Field(default="preview_only", max_length=200)
    needs_clarification: bool = False
    clarification_question: Optional[str] = None
    extracted_tasks: List[ExtractedTask] = Field(default_factory=list)
    target_date: Optional[str] = None
    target_task_id: Optional[str] = Field(default=None, pattern=r"^[a-fA-F0-9]{24}$")
    task_updates: Optional[TaskUpdateRequest] = None
    constraints: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.7, ge=0.0, le=1.0)

    @model_validator(mode="before")
    @classmethod
    def normalize_task_classification(cls, value: Any) -> Any:
        if not isinstance(value, dict):
            return value

        normalized = dict(value)
        raw_tasks = normalized.get("extracted_tasks", [])
        if not isinstance(raw_tasks, list):
            return normalized

        notes: List[str] = []
        tasks: List[Any] = []
        for raw_task in raw_tasks:
            if not isinstance(raw_task, dict):
                tasks.append(raw_task)
                continue
            task = dict(raw_task)
            for field, allowed, default in (
                ("category", TASK_CATEGORIES, "Personal"),
                ("priority", TASK_PRIORITIES, "Medium"),
            ):
                if field not in task:
                    continue
                raw_value = task[field]
                canonical = (
                    next(
                        (item for item in allowed if item.casefold() == raw_value.strip().casefold()),
                        None,
                    )
                    if isinstance(raw_value, str)
                    else None
                )
                if canonical is not None:
                    task[field] = canonical
                else:
                    task[field] = default
                    notes.append(
                        f"{AI_NORMALIZATION_PREFIX} Invalid task {field} defaulted to {default}."
                    )
            tasks.append(task)

        normalized["extracted_tasks"] = tasks
        if notes:
            constraints = normalized.get("constraints", [])
            if isinstance(constraints, list):
                normalized["constraints"] = [*constraints, *notes]
        return normalized

    @field_validator("target_date")
    @classmethod
    def validate_target_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Target date must use YYYY-MM-DD format.")
        try:
            datetime.strptime(value, "%Y-%m-%d")
        except ValueError as exc:
            raise ValueError("Target date is not a valid calendar date.") from exc
        return value

    @model_validator(mode="after")
    def validate_task_action(self) -> "StructuredCommand":
        if self.intent == "update_task":
            if not self.target_task_id or not self.task_updates:
                raise ValueError("Task updates require a target task and proposed changes.")
            if not self.task_updates.model_dump(exclude_unset=True):
                raise ValueError("Task updates must include at least one changed field.")
        elif self.intent == "delete_task" and not self.target_task_id:
            raise ValueError("Task deletion requires a target task.")
        return self


class RecommendationItem(BaseModel):
    title: str
    reason: str
    category: str = "General"
    priority: TaskPriority = "Medium"
    action_hint: str
    grounded_in: str


class ConversationTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=1500)


class ConversationAnswer(BaseModel):
    reply: str = Field(..., min_length=1, max_length=12000)


class AssistantTurn(BaseModel):
    response_type: AssistantResponseType
    reply: str = Field(..., min_length=1, max_length=12000)
    structured_command: Optional[StructuredCommand] = None

    @model_validator(mode="after")
    def validate_response_kind(self) -> "AssistantTurn":
        if self.response_type == "conversation" and self.structured_command is not None:
            raise ValueError("Conversational answers cannot include planner actions.")
        if self.response_type == "planner_action" and self.structured_command is None:
            raise ValueError("Planner actions require a structured command.")
        return self


class TaskActionPreview(BaseModel):
    action: Literal["update", "delete"]
    task_id: str
    title: str
    current_values: Dict[str, Any]
    proposed_changes: Dict[str, Any] = Field(default_factory=dict)


class AIChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1500)
    schedule_date: Optional[str] = None
    previous_command: Optional[StructuredCommand] = None
    history: List[ConversationTurn] = Field(default_factory=list, max_length=10)


class AIChatResponse(BaseModel):
    source: Literal["groq", "fallback"]
    fallback_used: bool
    reply: str
    response_type: AssistantResponseType = "planner_action"
    structured_command: Optional[StructuredCommand] = None
    schedule_preview: Optional[ScheduleResponse] = None
    study_preview: Optional[Dict[str, Any]] = None
    task_action_preview: Optional[TaskActionPreview] = None
    recommendations: List[RecommendationItem] = Field(default_factory=list)
    warning: Optional[str] = None


class AIRecommendationsResponse(BaseModel):
    source: Literal["groq", "fallback"]
    fallback_used: bool
    recommendations: List[RecommendationItem]
    data_summary: Dict[str, Any] = Field(default_factory=dict)
    warning: Optional[str] = None


class AIStatusResponse(BaseModel):
    configured: bool
    available: bool
    provider: str
    model: str
    semantic_search_enabled: bool
    fallback_mode: str
    message: str
