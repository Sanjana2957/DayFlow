from fastapi import APIRouter, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database.mongodb import mongodb_manager

router = APIRouter(tags=["Monitoring"])


@router.get("/health", summary="Health and database connectivity check")
def health_check() -> JSONResponse:
    settings = get_settings()
    db_status = mongodb_manager.ping()
    overall = "healthy" if db_status["status"] == "connected" else "degraded"
    http_status = status.HTTP_200_OK if overall == "healthy" else status.HTTP_503_SERVICE_UNAVAILABLE
    return JSONResponse(
        status_code=http_status,
        content={
            "status": overall,
            "app": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "database": db_status,
        },
    )


@router.get("/metrics", summary="Prometheus metrics endpoint", include_in_schema=False)
def metrics() -> Response:
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
