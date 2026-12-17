"""
Configuration module for ReviewLens.

Reads settings from environment variables and the local `.env` file using
Pydantic Settings so sensitive keys are never hard-coded in source files.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


# Resolve backend/.env regardless of where uvicorn or pytest is launched from.
BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BACKEND_DIR / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables / `.env`."""

    app_name: str = "AspectIQ: AI Product Review Intelligence"
    llm_provider: Literal["mock", "anthropic", "gemini"] = "mock"

    # Anthropic (Claude) configuration
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-3-5-haiku-latest"

    # Google Gemini configuration
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Database connection string (SQLite default; PostgreSQL supported via URL)
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'reviewlens.db').as_posix()}"

    # Extraction concurrency & retry settings
    concurrency: int = 5
    max_retries: int = 3

    # Comma-separated allowed CORS origins for the React frontend
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000,http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        """Return CORS origins as a clean list of strings."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def active_model_name(self) -> str:
        """Return the active model name corresponding to the chosen LLM provider."""
        if self.llm_provider == "anthropic":
            return self.anthropic_model
        if self.llm_provider == "gemini":
            return self.gemini_model
        return "mock-rule-based-v1"


def mask_secret(value: str) -> str:
    """Mask an API key so only the last 4 characters are visible in logs."""
    if not value:
        return "<not-set>"
    if len(value) <= 6:
        return "***"
    return f"{'*' * (len(value) - 4)}{value[-4:]}"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
