"""FastAPI backend exposing POST /verify for claim verification."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from backend.cache import SQLiteCache
from backend.cleaner import build_cache_key, clean_claim
from backend.clients import query_sources_concurrently
from backend.config import load_settings
from backend.schemas import HealthResponse, VerifyRequest, VerifyResponse
from backend.verdict import aggregate_verdict

settings = load_settings()
cache = SQLiteCache(db_path=settings.cache_db_path, ttl_hours=settings.cache_ttl_hours)

app = FastAPI(
    title="Real Time Fact Verifier API",
    description=(
        "Verifies news headlines and claims by cleaning input with regex, "
        "checking a SQLite cache, and querying Google Fact Check Tools API "
        "and a live news API concurrently."
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse, include_in_schema=False)
async def health_check() -> HealthResponse:
    """Lightweight readiness probe for local and cloud deployments."""
    return HealthResponse(
        status="ok",
        service="real-time-fact-verifier-backend",
        factcheck_api_configured=settings.factcheck_configured,
        news_api_provider=settings.news_provider,
        news_api_configured=settings.news_configured,
        cache_ttl_hours=settings.cache_ttl_hours,
    )


@app.post("/verify", response_model=VerifyResponse)
async def verify_claim(payload: VerifyRequest) -> VerifyResponse:
    """Clean a claim, check SQLite cache, query external APIs concurrently, and return a verdict."""
    cleaned_query = clean_claim(payload.claim)
    if not cleaned_query:
        raise HTTPException(
            status_code=422,
            detail="No searchable keywords remained after cleaning the input claim.",
        )

    cache_key = build_cache_key(cleaned_query, payload.language)

    if not payload.bypass_cache:
        cached_response = cache.get(cache_key)
        if cached_response is not None:
            return cached_response

    fact_checks, news_articles, warnings, cacheable = await query_sources_concurrently(
        cleaned_query,
        settings,
        language=payload.language,
    )

    verdict, explanation, is_recycled, oldest_date, newest_date = aggregate_verdict(
        fact_checks,
        news_count=len(news_articles),
        recycled_threshold_days=settings.recycled_threshold_days,
    )

    response = VerifyResponse(
        original_claim=payload.claim,
        cleaned_query=cleaned_query,
        verdict=verdict,
        explanation=explanation,
        fact_checks=fact_checks,
        news_articles=news_articles,
        is_recycled_claim=is_recycled,
        oldest_review_date=oldest_date,
        newest_review_date=newest_date,
        cached=False,
        checked_at=datetime.now(timezone.utc).isoformat(),
        warnings=warnings,
    )

    if cacheable:
        cache.set(cache_key, cleaned_query, response)

    return response
