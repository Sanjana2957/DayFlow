import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError
from starlette.routing import Match

from app.config import get_settings
from app.database.mongodb import mongodb_manager
from app.monitoring.logging_config import setup_logging
from app.monitoring.metrics import (
    DB_ERRORS_TOTAL,
    HTTP_REQUEST_DURATION_SECONDS,
    HTTP_REQUESTS_TOTAL,
)
from app.routes import ai, analytics, auth, calendar, categories, goals, health, notifications, planner, routines, study, tasks, users
from app.utils.exceptions import AppError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    setup_logging(settings.log_level)
    if settings.is_production:
        lower_secret = settings.jwt_secret_key.lower()
        placeholder_secrets = (
            not settings.jwt_secret_key.strip()
            or "change-me" in lower_secret
            or "dev-only" in lower_secret
            or "replace_with" in lower_secret
        )
        if placeholder_secrets:
            raise RuntimeError("Production JWT_SECRET_KEY must be explicitly configured.")
    logger.info("Starting %s (%s)...", settings.app_name, settings.environment)
    mongodb_manager.connect(settings)
    reminder_scheduler = None

    def reminder_job() -> None:
        if mongodb_manager.db is None:
            logger.warning("Reminder check skipped because MongoDB is unavailable.")
            return
        from app.services.notification_service import generate_notifications_for_all_users
        try:
            created = generate_notifications_for_all_users(mongodb_manager.db)
            logger.info("Reminder check completed; created %s notification(s).", created)
        except PyMongoError:
            logger.exception("Reminder check failed while accessing MongoDB.")
        except Exception:
            logger.exception("Reminder check failed unexpectedly.")

    if settings.enable_background_scheduler:
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            reminder_scheduler = BackgroundScheduler(timezone="UTC")
            reminder_scheduler.add_job(reminder_job, "interval", minutes=5, id="phase9-reminder-generator", replace_existing=True)
            reminder_scheduler.start()
        except Exception as exc:
            logger.warning("Reminder scheduler unavailable: %s", type(exc).__name__)
        reminder_job()
    else:
        logger.info("In-process background scheduler disabled via ENABLE_BACKGROUND_SCHEDULER.")
    yield
    if reminder_scheduler is not None:
        try:
            reminder_scheduler.shutdown(wait=False)
        except Exception:
            pass
    mongodb_manager.close()
    logger.info("Shutdown complete.")


def _normalize_metric_path(request: Request, api_prefix: str = "") -> str:
    """Return the low-cardinality route template for Prometheus labels."""
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if isinstance(route_path, str) and route_path:
        if api_prefix and request.url.path.startswith(f"{api_prefix}/") and not route_path.startswith(api_prefix):
            return f"{api_prefix}{route_path}"
        return route_path
    for candidate in request.app.routes:
        match, _child_scope = candidate.matches(request.scope)
        if match == Match.FULL:
            candidate_path = getattr(candidate, "path", None)
            if isinstance(candidate_path, str) and candidate_path:
                return candidate_path
    return "/unmatched"


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Backend API for the AI Adaptive Daily Life Planner. "
            "Combines secure authentication, MongoDB Atlas persistence, "
            "a deterministic scheduling engine, and AI-assisted planning."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS configuration
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def security_headers_middleware(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if settings.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        return response

    # Request logging & Prometheus metrics middleware
    @app.middleware("http")
    async def observability_middleware(request: Request, call_next):
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            duration = time.perf_counter() - start
            raw_path = request.url.path
            if settings.enable_prometheus_metrics and raw_path != "/metrics":
                metric_path = _normalize_metric_path(request, settings.api_prefix)
                HTTP_REQUESTS_TOTAL.labels(
                    method=request.method,
                    path=metric_path,
                    status_code=str(status_code),
                ).inc()
                HTTP_REQUEST_DURATION_SECONDS.labels(
                    method=request.method,
                    path=metric_path,
                ).observe(duration)
            logger.info(
                "%s %s -> %d (%.1fms)",
                request.method,
                raw_path,
                status_code,
                duration * 1000,
            )

    # Centralized exception handlers
    @app.exception_handler(AppError)
    async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        sanitized_errors = [
            {
                "field": ".".join(str(loc) for loc in err.get("loc", [])),
                "message": err.get("msg", "Invalid value."),
            }
            for err in exc.errors()
        ]
        return JSONResponse(
            status_code=422,
            content={
                "error_code": "validation_error",
                "message": "Request validation failed.",
                "details": {"errors": sanitized_errors},
            },
        )

    @app.exception_handler(PyMongoError)
    async def mongo_error_handler(_request: Request, exc: PyMongoError) -> JSONResponse:
        DB_ERRORS_TOTAL.labels(operation="request").inc()
        logger.error("Database error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=503,
            content={
                "error_code": "database_error",
                "message": "A database error occurred. Please try again later.",
                "details": {},
            },
        )

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "error_code": "internal_server_error",
                "message": "An unexpected internal server error occurred.",
                "details": {},
            },
        )

    # Register routers
    app.include_router(health.router)
    app.include_router(auth.router, prefix=settings.api_prefix)
    app.include_router(users.router, prefix=settings.api_prefix)
    app.include_router(tasks.router, prefix=settings.api_prefix)
    app.include_router(categories.router, prefix=settings.api_prefix)
    app.include_router(goals.router, prefix=settings.api_prefix)
    app.include_router(routines.router, prefix=settings.api_prefix)
    app.include_router(calendar.router, prefix=settings.api_prefix)
    app.include_router(planner.router, prefix=settings.api_prefix)
    app.include_router(ai.router, prefix=settings.api_prefix)
    app.include_router(study.router, prefix=settings.api_prefix)
    app.include_router(notifications.router, prefix=settings.api_prefix)
    app.include_router(analytics.router, prefix=settings.api_prefix)

    @app.get("/", tags=["Root"])
    def root() -> dict:
        return {
            "app": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    return app


app = create_app()
