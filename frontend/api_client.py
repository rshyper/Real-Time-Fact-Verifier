"""HTTP client wrapper for communicating with the FastAPI verification backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


class BackendError(Exception):
    """Raised when the FastAPI backend cannot be reached or returns an error."""


@dataclass(frozen=True)
class BackendHealth:
    reachable: bool
    factcheck_configured: bool = False
    news_provider: str = "gnews"
    news_configured: bool = False
    detail: str = ""


def resolve_backend_url(secrets: Any | None = None) -> str:
    """Resolve BACKEND_URL from Streamlit secrets, environment variables, or local default."""
    if secrets is not None:
        try:
            secret_url = secrets.get("BACKEND_URL")
            if secret_url:
                return str(secret_url).rstrip("/")
        except Exception:
            # Missing local secrets.toml raises StreamlitSecretNotFoundError.
            pass

    env_url = os.getenv("BACKEND_URL", "").strip()
    if env_url:
        return env_url.rstrip("/")

    return "http://localhost:8000"


def check_backend_health(backend_url: str, *, timeout: float = 3.0) -> BackendHealth:
    """Check whether the FastAPI backend is reachable and which API keys are configured."""
    url = f"{backend_url.rstrip('/')}/health"
    try:
        response = requests.get(url, timeout=timeout)
        response.raise_for_status()
        data = response.json()
        return BackendHealth(
            reachable=True,
            factcheck_configured=bool(data.get("factcheck_api_configured", False)),
            news_provider=str(data.get("news_api_provider", "gnews")),
            news_configured=bool(data.get("news_api_configured", False)),
        )
    except requests.exceptions.RequestException:
        return BackendHealth(
            reachable=False,
            detail=f"Cannot connect to backend at {backend_url}.",
        )
    except ValueError:
        return BackendHealth(
            reachable=False,
            detail=f"Unexpected response from backend health check at {backend_url}.",
        )


def verify_claim(
    claim: str,
    backend_url: str,
    *,
    language: str = "en",
    bypass_cache: bool = False,
    timeout: float = 15.0,
) -> dict[str, Any]:
    """Call POST /verify on the FastAPI backend with graceful error handling."""
    endpoint = f"{backend_url.rstrip('/')}/verify"
    payload = {
        "claim": claim,
        "language": language,
        "bypass_cache": bypass_cache,
    }

    try:
        response = requests.post(endpoint, json=payload, timeout=timeout)
    except requests.exceptions.Timeout as exc:
        raise BackendError(
            f"The verification request timed out after {int(timeout)} seconds. Please try again."
        ) from exc
    except requests.exceptions.ConnectionError as exc:
        raise BackendError(
            f"Could not connect to the backend at {backend_url}. "
            "Verify that FastAPI is running and BACKEND_URL is correct."
        ) from exc
    except requests.exceptions.RequestException as exc:
        raise BackendError(f"Network error while contacting backend: {exc}") from exc

    if response.status_code == 422:
        try:
            detail = response.json().get("detail", "Invalid claim input.")
        except ValueError:
            detail = "Invalid claim input."
        if isinstance(detail, list) and detail:
            first_msg = detail[0].get("msg", "Invalid claim input.")
            raise BackendError(str(first_msg))
        raise BackendError(str(detail))

    if response.status_code >= 400:
        raise BackendError(
            f"Backend returned HTTP {response.status_code}. Please check server logs and try again."
        )

    try:
        data = response.json()
    except ValueError as exc:
        raise BackendError("Backend returned invalid JSON data.") from exc

    if not isinstance(data, dict) or "verdict" not in data:
        raise BackendError("Backend response did not match the expected verification schema.")

    return data
