"""
Configuration for Enrollment Orchestrator
Standalone Temporal worker — no DB, no HTTP server.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Temporal
    temporal_host: str = "temporal:7233"

    # Enrollment Service base URL (HTTP calls only — no DB access)
    enrollment_service_url: str = "http://enrollment-service:8002"

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
