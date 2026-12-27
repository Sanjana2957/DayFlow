from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "AI Adaptive Daily Life Planner"
    app_version: str = "0.2.0"
    environment: str = Field(default="development", alias="ENVIRONMENT")
    debug: bool = Field(default=False, alias="DEBUG")
    api_prefix: str = Field(default="/api", alias="API_PREFIX")

    # MongoDB Atlas
    mongodb_uri: str = Field(default="", alias="MONGODB_URI")
    mongodb_database: str = Field(default="ai_daily_planner", alias="MONGODB_DATABASE")
    mongodb_server_selection_timeout_ms: int = Field(
        default=5000, alias="MONGODB_SERVER_SELECTION_TIMEOUT_MS"
    )

    # JWT Authentication
    jwt_secret_key: str = Field(
        default="dev-only-change-me-in-production", alias="JWT_SECRET_KEY"
    )
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(
        default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES", ge=1
    )

    # CORS
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173",
        alias="CORS_ORIGINS",
    )

    # Monitoring & Defaults
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    enable_prometheus_metrics: bool = Field(
        default=True, alias="ENABLE_PROMETHEUS_METRICS"
    )
    enable_background_scheduler: bool = Field(
        default=True, alias="ENABLE_BACKGROUND_SCHEDULER"
    )
    default_timezone: str = Field(default="UTC", alias="DEFAULT_TIMEZONE")

    # Groq Cloud API (Phases 6-7)
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_model: str = Field(default="openai/gpt-oss-20b", alias="GROQ_MODEL")
    groq_timeout_seconds: float = Field(default=20.0, alias="GROQ_TIMEOUT_SECONDS", ge=1.0, le=120.0)
    groq_max_retries: int = Field(default=2, alias="GROQ_MAX_RETRIES", ge=0, le=5)

    # Optional Hugging Face & FAISS semantic search
    enable_semantic_search: bool = Field(default=False, alias="ENABLE_SEMANTIC_SEARCH")
    hf_embedding_model: str = Field(
        default="sentence-transformers/all-MiniLM-L6-v2", alias="HF_EMBEDDING_MODEL"
    )
    hf_api_token: str = Field(default="", alias="HF_API_TOKEN")

    @property
    def is_groq_configured(self) -> bool:
        key = self.groq_api_key.strip()
        return bool(key) and "your_groq_api_key" not in key.lower()

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, value: str) -> str:
        return value.strip().lower()

    @property
    def cors_origins_list(self) -> List[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
        return origins or ["http://localhost:5173"]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
