from functools import lru_cache

from pydantic import PostgresDsn, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment-backed application settings."""

    model_config = SettingsConfigDict(
        env_prefix="IA_RH_",
        env_file=".env",
        extra="ignore",
    )

    app_name: str = "IA-RH API"
    environment: str = "development"
    version: str = "0.1.0"
    database_url: PostgresDsn = PostgresDsn(
        "postgresql+psycopg://ia_rh:ia_rh_dev@localhost:5432/ia_rh"
    )
    authentication_provider: str = "fake"
    storage_provider: str = "fake"
    antivirus_provider: str = "fake"
    candidate_document_max_bytes: int = 10 * 1024 * 1024
    rubric_suggestion_provider: str = "fake"
    interview_plan_provider: str = "fake"
    evaluation_provider: str = "fake"
    evaluation_second_pass_enabled: bool = False
    interview_session_provider: str = "fake"
    interview_notice_version: str = "interview-notice.v1"
    interview_resume_token_ttl_hours: int = 24
    cors_allowed_origins: str = "http://localhost:3000"
    livekit_url: str | None = None
    livekit_api_key: str | None = None
    livekit_api_secret: SecretStr | None = None
    livekit_agent_name: str = "ia-rh-interviewer"
    livekit_participant_token_ttl_seconds: int = 300

    @field_validator("database_url", mode="before")
    @classmethod
    def use_psycopg_driver(cls, value: object) -> object:
        """Normalize managed Postgres URLs for the installed async driver."""
        if isinstance(value, str) and value.startswith("postgresql://"):
            return value.replace("postgresql://", "postgresql+psycopg://", 1)
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
