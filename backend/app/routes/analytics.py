from datetime import date
from typing import Any, Dict, Literal

from fastapi import APIRouter, Depends, Query, Response
from fastapi.responses import PlainTextResponse

from app.dependencies import get_current_user, get_db
from app.schemas.analytics import AnalyticsRequest, ReportRequest
from app.services import analytics_service
from app.utils.exceptions import AppError

router = APIRouter(prefix="/analytics", tags=["Analytics and Reports"])


@router.post("/productivity")
def productivity(payload: AnalyticsRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    return analytics_service.get_analytics(db, current_user["_id"], payload)


@router.get("/productivity")
def productivity_range(
    start_date: date = Query(...),
    end_date: date = Query(...),
    compare_previous: bool = Query(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
):
    payload = AnalyticsRequest(
        start_date=start_date,
        end_date=end_date,
        compare_previous=compare_previous,
    )
    return analytics_service.get_analytics(db, current_user["_id"], payload)


@router.post("/reports")
def create_report(payload: ReportRequest, current_user: Dict[str, Any] = Depends(get_current_user), db: Any = Depends(get_db)):
    if payload.report_type == "study" and current_user.get("persona") != "student":
        raise AppError(
            "Study reports are available only to student profiles.",
            status_code=403,
            error_code="student_profile_required",
        )
    return analytics_service.build_report(
        db, current_user["_id"], payload.report_type,
        payload.start_date, payload.end_date, payload.compare_previous,
    )


@router.get("/reports/{report_type}/csv")
def export_report_csv(
    report_type: Literal["daily", "weekly", "monthly", "tasks", "goals", "habits", "schedule", "study", "personal"],
    start_date: date = Query(...),
    end_date: date = Query(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
    db: Any = Depends(get_db),
):
    if end_date < start_date:
        raise AppError(
            "end_date must be on or after start_date.",
            status_code=422,
            error_code="invalid_date_range",
        )
    if (end_date - start_date).days > 366:
        raise AppError(
            "Report range cannot exceed 366 days.",
            status_code=422,
            error_code="invalid_date_range",
        )
    if report_type == "study" and current_user.get("persona") != "student":
        raise AppError(
            "Study reports are available only to student profiles.",
            status_code=403,
            error_code="student_profile_required",
        )
    report = analytics_service.build_report(
        db, current_user["_id"], report_type,
        start_date, end_date, True,
    )
    csv_text = analytics_service.report_csv(report)
    return PlainTextResponse(
        csv_text,
        headers={"Content-Disposition": f'attachment; filename="{report_type}-report.csv"'},
        media_type="text/csv",
    )
