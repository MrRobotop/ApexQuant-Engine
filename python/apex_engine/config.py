"""Application configuration primitives."""

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApexSettings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_prefix="APEX_", env_file=".env", extra="ignore")

    env: str = "development"
    artifact_root: Path = Field(default=Path("artifacts"))
    log_level: str = "INFO"


def load_settings() -> ApexSettings:
    """Load Apex settings."""
    return ApexSettings()

