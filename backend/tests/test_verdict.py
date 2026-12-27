"""Unit tests for the 4-label verdict mapper and aggregation logic."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.schemas import FactCheckSource
from backend.verdict import aggregate_verdict, map_rating


@pytest.mark.parametrize(
    ("raw_rating", "expected"),
    [
        ("True", "TRUE"),
        ("Mostly True", "TRUE"),
        ("Correct", "TRUE"),
        ("Verified", "TRUE"),
        ("False", "FALSE"),
        ("Pants on Fire", "FALSE"),
        ("Four Pinocchios", "FALSE"),
        ("Fabricated", "FALSE"),
        ("Hoax", "FALSE"),
        ("Debunked", "FALSE"),
        ("Misleading", "MISLEADING"),
        ("Mostly False", "MISLEADING"),
        ("Partly False", "MISLEADING"),
        ("Half True", "MISLEADING"),
        ("Missing context", "MISLEADING"),
        ("Cherry Picks", "MISLEADING"),
        ("Distorts the Facts", "MISLEADING"),
        ("Altered video", "MISLEADING"),
        ("Labeled Satire", "MISLEADING"),
        ("Mixture", "MISLEADING"),
        ("Unproven", "UNVERIFIED"),
        ("No evidence", "UNVERIFIED"),
        ("Inconclusive", "UNVERIFIED"),
        ("", "UNVERIFIED"),
        (None, "UNVERIFIED"),
    ],
)
def test_map_rating_covers_four_canonical_labels(raw_rating, expected):
    assert map_rating(raw_rating) == expected


def _make_source(rating: str, review_date: str | None = "2026-12-01") -> FactCheckSource:
    return FactCheckSource(
        publisher_name="Example FactCheck",
        url="https://example.org/check",
        textual_rating=rating,
        normalized_rating=map_rating(rating),
        review_date=review_date,
    )


def test_aggregate_verdict_no_sources_is_unverified():
    verdict, explanation, is_recycled, oldest, newest = aggregate_verdict([], news_count=2)
    assert verdict == "UNVERIFIED"
    assert "2 related news article" in explanation
    assert is_recycled is False
    assert oldest is None
    assert newest is None


def test_aggregate_verdict_conflicting_true_and_false_becomes_misleading():
    sources = [_make_source("True"), _make_source("False")]
    verdict, explanation, _, _, _ = aggregate_verdict(sources)
    assert verdict == "MISLEADING"
    assert "Conflicting" in explanation


def test_aggregate_verdict_detects_old_recycled_claim():
    now = datetime(2026, 12, 27, tzinfo=timezone.utc)
    sources = [
        _make_source("False", review_date="2024-03-10"),
        _make_source("Hoax", review_date="2025-01-15"),
    ]
    verdict, explanation, is_recycled, oldest, newest = aggregate_verdict(
        sources,
        recycled_threshold_days=180,
        now=now,
    )
    assert verdict == "FALSE"
    assert is_recycled is True
    assert oldest == "2024-03-10"
    assert newest == "2025-01-15"
    assert "recycled" in explanation.lower()
