"""Application settings loaded from environment variables and .env."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
# Load root .env if present; existing environment variables take precedence.
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(Path(__file__).resolve().parent / ".env")


@dataclass(frozen=True)
class Settings:
    google_factcheck_api_key: str
    news_provider: str
    gnews_api_key: str
    newsdata_api_key: str
    cache_ttl_hours: float
    cache_db_path: Path
    http_timeout_seconds: float
    cors_origins: list[str]
    recycled_threshold_days: int = 180

    @property
    def active_news_api_key(self) -> str:
        if self.news_provider == "newsdata":
            return self.newsdata_api_key
        return self.gnews_api_key

    @property
    def factcheck_configured(self) -> bool:
        key = self.google_factcheck_api_key
        return bool(key) and not key.startswith("your_")

    @property
    def news_configured(self) -> bool:
        key = self.active_news_api_key
        return bool(key) and not key.startswith("your_")


def load_settings() -> Settings:
    raw_db_path = os.getenv("CACHE_DB_PATH", "").strip()
    cache_db_path = (
        Path(raw_db_path)
        if raw_db_path
        else Path(__file__).resolve().parent / "cache.db"
    )

    raw_origins = os.getenv("CORS_ORIGINS", "*").strip()
    cors_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    if not cors_origins:
        cors_origins = ["*"]

    news_provider = os.getenv("NEWS_PROVIDER", "gnews").strip().lower()
    if news_provider not in {"gnews", "newsdata"}:
        news_provider = "gnews"

    try:
        cache_ttl_hours = max(0.0, float(os.getenv("CACHE_TTL_HOURS", "6")))
    except ValueError:
        cache_ttl_hours = 6.0

    try:
        http_timeout_seconds = max(1.0, float(os.getenv("HTTP_TIMEOUT_SECONDS", "8.0")))
    except ValueError:
        http_timeout_seconds = 8.0

    return Settings(
        google_factcheck_api_key=os.getenv("GOOGLE_FACTCHECK_API_KEY", "").strip(),
        news_provider=news_provider,
        gnews_api_key=os.getenv("GNEWS_API_KEY", "").strip(),
        newsdata_api_key=os.getenv("NEWSDATA_API_KEY", "").strip(),
        cache_ttl_hours=cache_ttl_hours,
        cache_db_path=cache_db_path,
        http_timeout_seconds=http_timeout_seconds,
        cors_origins=cors_origins,
    )
