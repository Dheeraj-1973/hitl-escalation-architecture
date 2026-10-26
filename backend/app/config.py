"""Application configuration.

Values are read from environment variables or from a `.env` file in the
`backend/` folder. See `backend/.env.example` for every option.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
FRONTEND_DIR = PROJECT_DIR / "frontend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database. PostgreSQL is the intended store; when DATABASE_URL is empty
    # the app falls back to a local SQLite file so a demo still runs.
    database_url: str = Field(default="", alias="DATABASE_URL")
    sqlite_fallback_path: str = Field(default=str(BACKEND_DIR / "hitl_demo.db"), alias="SQLITE_FALLBACK_PATH")

    # Decision policy
    escalation_threshold: float = Field(default=0.80, alias="ESCALATION_THRESHOLD")

    # Demo interpreter: the simulated confidence assigned to every value the
    # rule-based interpreter extracts. It is NOT a model probability.
    demo_default_confidence: float = Field(default=0.90, alias="DEMO_DEFAULT_CONFIDENCE")

    # Web
    cors_origins: str = Field(
        default="http://localhost:5500,http://127.0.0.1:5500,http://localhost:8000,http://127.0.0.1:8000",
        alias="CORS_ORIGINS",
    )
    serve_frontend: bool = Field(default=True, alias="SERVE_FRONTEND")

    @field_validator("escalation_threshold", "demo_default_confidence")
    @classmethod
    def _unit_interval(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("must be between 0.0 and 1.0")
        return v

    @property
    def effective_database_url(self) -> str:
        url = self.database_url.strip()
        if not url:
            return f"sqlite:///{self.sqlite_fallback_path}"
        # Accept the common "postgresql://" form and use the psycopg 3 driver.
        if url.startswith("postgresql://"):
            url = "postgresql+psycopg://" + url[len("postgresql://"):]
        elif url.startswith("postgres://"):
            url = "postgresql+psycopg://" + url[len("postgres://"):]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
