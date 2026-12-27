"""Unit tests for the regex-based claim cleaner."""

from __future__ import annotations

from backend.cleaner import build_cache_key, clean_claim, simplify_query


def test_strips_urls_emojis_and_spam_phrases():
    raw = (
        "🚨BREAKING NEWS!! Shocking truth: NASA confirms water on the Moon!! "
        "Share before deleted https://t.co/xyz123 #SpaceNews @nasa"
    )
    cleaned = clean_claim(raw)
    assert "http" not in cleaned
    assert "BREAKING" not in cleaned.upper()
    assert "SHOCKING" not in cleaned.upper()
    assert "Share before deleted".lower() not in cleaned.lower()
    assert "🚨" not in cleaned
    assert "@nasa" not in cleaned
    assert "NASA confirms water on the Moon" in cleaned


def test_strips_bracketed_tags_and_smart_punctuation():
    raw = "[VIDEO] (URGENT) Central bank announces “new policy” — read more!!!"
    cleaned = clean_claim(raw)
    assert "VIDEO" not in cleaned
    assert "URGENT" not in cleaned
    assert "read more" not in cleaned.lower()
    assert "Central bank announces new policy" == cleaned


def test_truncates_overly_long_headlines_to_concise_query():
    raw = (
        "Scientists at the international observatory released a comprehensive new study "
        "examining distant exoplanet atmospheres across twenty different star systems this year"
    )
    cleaned = clean_claim(raw, max_words=10)
    assert len(cleaned.split()) == 10


def test_handles_blank_or_emoji_only_input():
    assert clean_claim("") == ""
    assert clean_claim("🔥🚨 https://example.com") == ""


def test_cache_key_is_deterministic_and_case_insensitive():
    key_a = build_cache_key("NASA Confirms   Water", "en")
    key_b = build_cache_key("nasa confirms water", "EN")
    key_c = build_cache_key("nasa confirms water", "hi")
    assert key_a == key_b
    assert key_a != key_c


def test_simplify_query_removes_stopwords_and_limits_words():
    assert simplify_query("NASA is confirming the water on the Moon", max_words=3) == "NASA confirming water"
    assert simplify_query("Drinking bleach cures viral infections", max_words=2) == "Drinking bleach"
