"""Configuration anchored at the repository root, not the process directory."""
from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    app_name: str = "PromiseGate AI"
    app_env: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    api_version: str = "v1"
    database_url: str = f"sqlite:///{(ROOT / 'data' / 'promisegate.db').as_posix()}"
    frontend_url: str = "http://localhost:5173"
    jwt_secret: str = ""
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = Field(default=15, gt=0, le=1440)
    refresh_token_expire_days: int = Field(default=7, gt=0, le=30)
    internal_api_token: str = ""
    max_repair_attempts: int = Field(default=3, gt=0)
    agent_job_lease_seconds: int = Field(default=300, gt=0)
    agent_poll_interval_seconds: int = Field(default=30, gt=0)
    log_level: str = "INFO"

    @model_validator(mode="after")
    def validate_secrets(self):
        if len(self.jwt_secret) < 32 or len(self.internal_api_token) < 32:
            raise ValueError("JWT_SECRET and INTERNAL_API_TOKEN must each be at least 32 characters")
        if self.jwt_algorithm != "HS256":
            raise ValueError("Only HS256 is supported")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
