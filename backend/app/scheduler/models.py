from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

ItemType = Literal["task", "break", "appointment", "routine", "completed"]


@dataclass
class Interval:
    start: datetime
    end: datetime

    @property
    def duration_minutes(self) -> int:
        return max(0, int((self.end - self.start).total_seconds() // 60))


@dataclass
class CandidateTask:
    task_id: str
    title: str
    category: str
    priority: str
    status: str
    estimated_duration_minutes: int
    deadline: Optional[datetime] = None
    start_time: Optional[datetime] = None
    is_fixed: bool = False
    postpone_count: int = 0
    goal_relevant: bool = False
    priority_score: float = 0.0
    priority_explanation: str = ""


@dataclass
class ScheduleBlock:
    item_type: ItemType
    title: str
    start_utc: datetime
    end_utc: datetime
    task_id: Optional[str] = None
    category: str = "General"
    priority: Optional[str] = None
    locked: bool = False
    explanation: str = ""


@dataclass
class UnscheduledItem:
    task_id: str
    title: str
    category: str
    priority: str
    estimated_duration_minutes: int
    priority_score: float
    reason: str


@dataclass
class ScheduleConflict:
    conflict_type: str
    severity: Literal["error", "warning"]
    message: str
    item_titles: List[str] = field(default_factory=list)


@dataclass
class ScheduleResult:
    schedule_date: str
    timezone: str
    items: List[ScheduleBlock]
    unscheduled: List[UnscheduledItem]
    conflicts: List[ScheduleConflict]
    feasible: bool
    total_scheduled_minutes: int
    total_break_minutes: int
    available_minutes: int
    summary: Dict[str, Any] = field(default_factory=dict)
