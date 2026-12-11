"""Application configuration loaded from environment variables and .env."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Email Agent."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Iris"
    host: str = "127.0.0.1"
    port: int = 8000

    data_dir: Path = Path("data")
    db_path: Path = Path("data/email_agent.db")
    browser_profile_dir: Path = Path("data/browser_profile")
    attachments_dir: Path = Path("data/attachments")
    tts_dir: Path = Path("data/tts")

    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:4b"
    ollama_num_ctx: int = 4096
    ollama_temperature: float = 0.1

    sync_interval_hours: float = 6.0
    gmail_search_window_hours: int = 24
    max_emails_per_sync: int = 40

    ingestor_mode: Literal["playwright", "mock"] = "playwright"
    headless_scrape: bool = True
    browser_channel: str | None = "chrome"

    enable_toast_notifications: bool = True

    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]


def ensure_data_dirs(settings: Settings) -> None:
    """Ensure local persistence directories exist."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    settings.browser_profile_dir.mkdir(parents=True, exist_ok=True)
    settings.attachments_dir.mkdir(parents=True, exist_ok=True)
    settings.tts_dir.mkdir(parents=True, exist_ok=True)
