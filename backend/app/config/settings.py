"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Mock Interview Coach"
    environment: str = "development"
    debug: bool = True

    # Database
    database_url: str = "sqlite+aiosqlite:///./data/mock_interview.db"

    # Security
    jwt_secret: str = "dev-local-change-me-in-production-32bytes-min"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440
    cors_origins: str = "http://localhost:3000,http://localhost:8080"

    # Storage & CV limits
    storage_dir: Path = Path("./data/storage")
    max_cv_size_mb: int = 15
    max_cv_pages: int = 15
    max_audio_mb: int = 25
    retain_audio_temp: bool = False

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_question_model: str = "qwen2.5:3b-instruct"
    ollama_evaluator_model: str = "qwen2.5:3b-instruct"
    ollama_timeout_seconds: float = 60.0
    ollama_keep_alive: str = "2m"

    # Whisper
    whisper_model_size: str = "small"
    whisper_compute_type: str = "int8"
    whisper_device: str = "cpu"

    # Vision
    cv_sample_fps: float = 3.0

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @model_validator(mode="after")
    def _validate_production_secrets(self) -> "Settings":
        weak = self.jwt_secret.startswith("dev-local-change-me") or len(self.jwt_secret) < 32
        if self.environment.lower() == "production":
            if weak:
                raise ValueError(
                    "JWT_SECRET is weak/default. Set a random secret of at least 32 chars in production."
                )
            if self.debug:
                raise ValueError("DEBUG must be false in production.")
            if "*" in self.cors_origin_list:
                raise ValueError("CORS_ORIGINS must not contain '*' in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    return settings
