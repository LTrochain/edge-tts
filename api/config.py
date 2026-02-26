"""
Configuration settings for the Edge TTS API.
"""

from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # API Settings
    api_title: str = "Edge TTS API"
    api_description: str = "Microsoft Edge Text-to-Speech API with 400+ voices and streaming support"
    api_version: str = "1.0.0"
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    # TTS Defaults
    default_voice: str = Field(default="en-US-AriaNeural", alias="DEFAULT_VOICE")

    # Database Settings
    database_url: str = Field(
        default="sqlite:///./data/edge_tts.db",
        alias="DATABASE_URL",
    )

    # API Key Settings
    api_key_enabled: bool = Field(default=True, alias="API_KEY_ENABLED")
    master_api_key: str = Field(default="", alias="MASTER_API_KEY")

    # Rate Limiting
    rate_limit_requests: int = Field(default=100, alias="RATE_LIMIT_REQUESTS")
    rate_limit_window: int = Field(default=60, alias="RATE_LIMIT_WINDOW")

    # Logging
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_file: str = Field(default="./data/logs/api.log", alias="LOG_FILE")

    # Dashboard
    dashboard_enabled: bool = Field(default=True, alias="DASHBOARD_ENABLED")

    # Storage
    audio_cache_dir: str = Field(default="./data/cache", alias="AUDIO_CACHE_DIR")

    class Config:
        env_file = ".env"
        extra = "ignore"


def get_settings() -> Settings:
    """Get settings instance."""
    return Settings()


def ensure_directories():
    """Ensure all required directories exist."""
    settings = get_settings()
    Path("./data").mkdir(parents=True, exist_ok=True)
    Path(settings.log_file).parent.mkdir(parents=True, exist_ok=True)
    Path(settings.audio_cache_dir).mkdir(parents=True, exist_ok=True)
