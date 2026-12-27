from typing import Any, Dict, Optional


class AppError(Exception):
    """Base application exception mapped to a clean JSON HTTP response."""

    def __init__(
        self,
        message: str,
        status_code: int = 400,
        error_code: str = "app_error",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code
        self.details = details or {}


class DatabaseUnavailableError(AppError):
    """Raised when MongoDB is not configured or unreachable."""

    def __init__(self, message: str = "Database is currently unavailable.") -> None:
        super().__init__(
            message=message,
            status_code=503,
            error_code="database_unavailable",
        )


class ConflictError(AppError):
    def __init__(self, message: str) -> None:
        super().__init__(message=message, status_code=409, error_code="conflict")


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Invalid authentication credentials.") -> None:
        super().__init__(message=message, status_code=401, error_code="unauthorized")


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found.") -> None:
        super().__init__(message=message, status_code=404, error_code="not_found")
