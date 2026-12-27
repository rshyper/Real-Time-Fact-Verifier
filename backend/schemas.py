"""Strict Pydantic schemas for the FastAPI verification API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator

VerdictLabel = Literal["TRUE", "FALSE", "MISLEADING", "UNVERIFIED"]


class VerifyRequest(BaseModel):
    claim: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="Raw news headline, viral forward, or factual claim to verify.",
        examples=["BREAKING!! NASA confirms water found on the Moon!! https://t.co/abc"],
    )
    language: str = Field(
        default="en",
        min_length=2,
        max_length=5,
        description="ISO 639-1 language code for API searches (e.g., en, hi, es).",
    )
    bypass_cache: bool = Field(
        default=False,
        description="Set true to skip the SQLite cache and query external APIs directly.",
    )

    @field_validator("claim")
    @classmethod
    def validate_claim_not_blank(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 3:
            raise ValueError("Claim must contain at least 3 non-whitespace characters.")
        return stripped

    @field_validator("language")
    @classmethod
    def normalize_language(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not cleaned.isalpha():
            raise ValueError("Language code must contain only ASCII letters.")
        return cleaned


class FactCheckSource(BaseModel):
    claim_text: str = Field(default="")
    claimant: str | None = Field(default=None)
    publisher_name: str = Field(default="Unknown publisher")
    publisher_site: str | None = Field(default=None)
    title: str | None = Field(default=None)
    url: str
    review_date: str | None = Field(default=None, description="ISO date string if provided.")
    textual_rating: str = Field(default="Unrated")
    normalized_rating: VerdictLabel = Field(default="UNVERIFIED")
    language_code: str | None = Field(default=None)


class NewsArticle(BaseModel):
    title: str
    description: str | None = Field(default=None)
    url: str
    source_name: str = Field(default="Unknown source")
    domain: str = Field(default="")
    published_at: str | None = Field(default=None)
    image_url: str | None = Field(default=None)
    is_trusted: bool = Field(default=False)


class VerifyResponse(BaseModel):
    original_claim: str
    cleaned_query: str
    verdict: VerdictLabel
    explanation: str
    fact_checks: list[FactCheckSource] = Field(default_factory=list)
    news_articles: list[NewsArticle] = Field(default_factory=list)
    is_recycled_claim: bool = Field(
        default=False,
        description="True when the newest matching fact-check review is over 180 days old.",
    )
    oldest_review_date: str | None = Field(default=None)
    newest_review_date: str | None = Field(default=None)
    cached: bool = Field(default=False)
    checked_at: str
    warnings: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    factcheck_api_configured: bool
    news_api_provider: str
    news_api_configured: bool
    cache_ttl_hours: float
