"""Unit tests for SQLite cache hit, miss, overwrite, and TTL expiry."""

from __future__ import annotations

from pathlib import Path

from backend.cache import SQLiteCache
from backend.schemas import VerifyResponse


def _sample_response(query: str) -> VerifyResponse:
    return VerifyResponse(
        original_claim=query,
        cleaned_query=query,
        verdict="TRUE",
        explanation="Matched verified fact-check.",
        checked_at="2026-12-27T12:00:00+00:00",
    )


def test_cache_miss_then_hit(tmp_path: Path):
    cache = SQLiteCache(tmp_path / "test_cache.db", ttl_hours=2.0)
    assert cache.get("missing", now=1000.0) is None

    cache.set("k1", "nasa moon water", _sample_response("nasa moon water"), now=1000.0)
    hit = cache.get("k1", now=1000.0 + 3600.0)
    assert hit is not None
    assert hit.cached is True
    assert hit.verdict == "TRUE"
    assert hit.cleaned_query == "nasa moon water"


def test_cache_expires_after_ttl(tmp_path: Path):
    cache = SQLiteCache(tmp_path / "test_cache.db", ttl_hours=1.0)
    cache.set("k1", "sample claim", _sample_response("sample claim"), now=1000.0)

    # Still valid 1 second before TTL expiry
    assert cache.get("k1", now=4599.0) is not None
    # Expired exactly at TTL boundary
    assert cache.get("k1", now=4600.0) is None


def test_purge_expired_removes_only_stale_rows(tmp_path: Path):
    cache = SQLiteCache(tmp_path / "test_cache.db", ttl_hours=1.0)
    cache.set("old", "old claim", _sample_response("old claim"), now=100.0)
    cache.set("fresh", "fresh claim", _sample_response("fresh claim"), now=3000.0)

    removed = cache.purge_expired(now=4000.0)
    assert removed == 1
    assert cache.get("old", now=4000.0) is None
    assert cache.get("fresh", now=4000.0) is not None
