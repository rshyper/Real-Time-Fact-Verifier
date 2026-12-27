"""Headless UI tests for the Streamlit frontend using AppTest."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

FRONTEND_DIR = Path(__file__).resolve().parent.parent
APP_PATH = FRONTEND_DIR / "app.py"

if str(FRONTEND_DIR) not in sys.path:
    sys.path.insert(0, str(FRONTEND_DIR))

import api_client  # noqa: E402


def test_app_renders_verdict_sources_and_trusted_news():
    mock_health = api_client.BackendHealth(
        reachable=True,
        factcheck_configured=True,
        news_provider="gnews",
        news_configured=True,
    )
    mock_result = {
        "original_claim": "NASA confirms water on the Moon",
        "cleaned_query": "NASA confirms water on the Moon",
        "verdict": "TRUE",
        "explanation": "Based on 1 published fact-check review (TRUE: 1), the overall verdict is TRUE.",
        "is_recycled_claim": False,
        "oldest_review_date": "2026-11-01",
        "newest_review_date": "2026-11-01",
        "cached": False,
        "checked_at": "2026-12-27T12:00:00+00:00",
        "warnings": [],
        "fact_checks": [
            {
                "claim_text": "NASA confirmed water molecules on sunlit Moon surface",
                "publisher_name": "PolitiFact",
                "url": "https://www.politifact.com/example",
                "review_date": "2026-11-01",
                "textual_rating": "True",
                "normalized_rating": "TRUE",
            }
        ],
        "news_articles": [
            {
                "title": "Lunar water discovery confirmed",
                "description": "New observations expand lunar map.",
                "url": "https://www.reuters.com/science/example",
                "source_name": "Reuters",
                "domain": "reuters.com",
                "published_at": "2026-11-02T10:00:00Z",
                "is_trusted": True,
            }
        ],
    }

    with (
        patch("api_client.check_backend_health", return_value=mock_health),
        patch("api_client.verify_claim", return_value=mock_result),
    ):
        at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
        assert not at.exception

        at.text_area(key="claim_input").set_value("NASA confirms water on the Moon")
        at.form_submit_button[0].click().run()

        assert not at.exception
        assert len(at.success) == 1
        assert "TRUE" in at.success[0].value
        assert len(at.link_button) == 2


def test_app_shows_error_banner_when_backend_unreachable():
    mock_health = api_client.BackendHealth(reachable=False, detail="Cannot connect")
    with (
        patch("api_client.check_backend_health", return_value=mock_health),
        patch(
            "api_client.verify_claim",
            side_effect=api_client.BackendError("Could not connect to the backend."),
        ),
    ):
        at = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
        assert not at.exception

        at.text_area(key="claim_input").set_value("Some claim to test error handling")
        at.form_submit_button[0].click().run()

        assert not at.exception
        assert len(at.error) == 1
        assert "Could not connect" in at.error[0].value
