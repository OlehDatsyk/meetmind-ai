"""
MeetMind AI - config.py

Centralised application configuration, loaded from environment variables
(and a local .env file during development via python-dotenv).

No secrets ever have default real values here - only safe defaults for
non-secret behaviour (model names, limits, paths).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# Load .env if present. Safe to call even if the file doesn't exist (e.g. on Render,
# where real environment variables are injected by the platform instead).
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent


def _get_bool(name: str, default: bool) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Application settings. Instantiated once via get_settings()."""

    # ---- App metadata ----
    APP_NAME: str = "MeetMind AI"
    APP_SUBTITLE: str = "AI-Powered Meeting Transcription, Intelligence & Action Assistant"
    APP_AUTHOR: str = "Oleh Datsyk"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    IS_PRODUCTION: bool = APP_ENV.lower() == "production"

    # ---- AI provider keys (never exposed to the frontend) ----
    OPENAI_API_KEY: str | None = os.getenv("OPENAI_API_KEY") or None
    ANTHROPIC_API_KEY: str | None = os.getenv("ANTHROPIC_API_KEY") or None
    GEMINI_API_KEY: str | None = os.getenv("GEMINI_API_KEY") or None

    OPENAI_MODEL: str = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    ANTHROPIC_MODEL: str = os.getenv("ANTHROPIC_MODEL", "claude-3-5-haiku-20241022")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    PRIMARY_AI_PROVIDER: str = os.getenv("PRIMARY_AI_PROVIDER", "automatic").lower()

    # ---- Transcription ----
    TRANSCRIPTION_MODEL: str = os.getenv("TRANSCRIPTION_MODEL", "whisper-1")

    # ---- Database ----
    DATABASE_URL: str = os.getenv("DATABASE_URL", f"sqlite:///{(BASE_DIR / 'data' / 'meetmind.db').as_posix()}")

    # ---- Storage ----
    UPLOAD_DIR: Path = Path(os.getenv("UPLOAD_DIR", "data/uploads"))
    if not UPLOAD_DIR.is_absolute():
        UPLOAD_DIR = BASE_DIR / UPLOAD_DIR
    MAX_AUDIO_UPLOAD_MB: int = int(os.getenv("MAX_AUDIO_UPLOAD_MB", "25"))
    MAX_AUDIO_UPLOAD_BYTES: int = MAX_AUDIO_UPLOAD_MB * 1024 * 1024
    DELETE_AUDIO_AFTER_TRANSCRIPTION: bool = _get_bool("DELETE_AUDIO_AFTER_TRANSCRIPTION", False)

    ALLOWED_AUDIO_EXTENSIONS: set[str] = {".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4"}
    ALLOWED_AUDIO_MIME_PREFIXES: tuple[str, ...] = ("audio/", "video/webm", "video/mp4", "application/octet-stream")

    # ---- CORS ----
    ALLOWED_ORIGINS: list[str] = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()]

    # ---- Misc ----
    SESSION_SECRET: str = os.getenv("SESSION_SECRET", "meetmind-dev-secret-change-in-production")

    def ensure_dirs(self) -> None:
        self.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        (BASE_DIR / "data").mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
