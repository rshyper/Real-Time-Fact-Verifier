"""Integration tests for the FastAPI POST /verify endpoint with mocked external calls."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend import main as backend_main
from backend.cache import SQLiteCache
from backend.schemas import FactCheckSource, NewsArticle


def test_health_endpoint():
    client = TestClient(backend_main.app)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"


def test_verify_cleans_claim_aggregates_verdict_and_caches(tmp_path: Path):
    temp_cache = SQLiteCache(tmp_path / "api_cache.db", ttl_hours=6.0)
    fake_fact_checks = [
        FactCheckSource(
            claim_text="Drinking bleach cures infections",
            publisher_name="Reuters Fact Check",
            url="https://www.reuters.com/fact-check/example",
            review_date="2026-11-15",
            textual_rating="False",
            normalized_rating="FALSE",
        )
    ]
    fake_news = [
        NewsArticle(
            title="Health officials warn against bleach",
            description="Official safety guidance.",
            url="https://apnews.com/article/example",
            source_name="AP News",
            domain="apnews.com",
            published_at="2026-11-16T08:00:00Z",
            is_trusted=True,
        )
    ]
    mock_query = AsyncMock(return_value=(fake_fact_checks, fake_news, [], True))

    with (
        patch.object(backend_main, "cache", temp_cache),
        patch.object(backend_main, "query_sources_concurrently", mock_query),
    ):
        client = TestClient(backend_main.app)
        payload = {"claim": "🚨BREAKING!! Drinking bleach cures infections!! https://t.co/abc"}

        first = client.post("/verify", json=payload)
        assert first.status_code == 200
        body_1 = first.json()
        assert body_1["verdict"] == "FALSE"
        assert body_1["cached"] is False
        assert "BREAKING" not in body_1["cleaned_query"]
        assert len(body_1["fact_checks"]) == 1
        assert body_1["news_articles"][0]["is_trusted"] is True
        assert mock_query.await_count == 1

        # Second identical request should hit SQLite cache without calling external APIs again.
        second = client.post("/verify", json=payload)
        assert second.status_code == 200
        body_2 = second.json()
        assert body_2["cached"] is True
        assert body_2["verdict"] == "FALSE"
        assert mock_query.await_count == 1


def test_verify_rejects_blank_or_emoji_only_claims():
    client = TestClient(backend_main.app)
    res_blank = client.post("/verify", json={"claim": "   "})
    assert res_blank.status_code == 422

    res_emoji = client.post("/verify", json={"claim": "🚨🔥 https://example.com"})
    assert res_emoji.status_code == 422
