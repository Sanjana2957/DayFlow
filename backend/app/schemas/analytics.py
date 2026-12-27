from datetime import date
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator

from pydantic import BaseModel, Field


class AnalyticsRequest(BaseModel):
    start_date: date
    end_date: date
    compare_previous: bool = True

    @model_validator(mode="after")
    def validate_range(self) -> "AnalyticsRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("Analytics range cannot exceed 366 days.")
        return self


class ReportRequest(BaseModel):
    report_type: Literal[
        "daily", "weekly", "monthly", "tasks", "goals", "habits", "schedule", "study", "personal"
    ] = "personal"
    start_date: date
    end_date: date
    compare_previous: bool = True

    @model_validator(mode="after")
    def validate_range(self) -> "ReportRequest":
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date.")
        if (self.end_date - self.start_date).days > 366:
            raise ValueError("Report range cannot exceed 366 days.")
        return self
