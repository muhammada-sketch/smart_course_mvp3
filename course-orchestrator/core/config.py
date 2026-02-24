"""
Configuration for Course Orchestrator
Standalone Temporal worker — no DB, no HTTP server.
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Temporal
    temporal_host: str = "temporal:7233"

    # Course Service base URL (HTTP calls only — no DB access)
    course_service_url: str = "http://course-service:8001"

    class Config:
        env_file = ".env"
        case_sensitive = False


@lru_cache()
def get_settings() -> Settings:
    return Settings()
