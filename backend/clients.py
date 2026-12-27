"""Concurrent async HTTP clients for Google Fact Check Tools API and GNews / NewsData.io."""

from __future__ import annotations

import asyncio
from urllib.parse import urlparse

import httpx

from backend.cleaner import simplify_query
from backend.config import Settings
from backend.schemas import FactCheckSource, NewsArticle
from backend.verdict import map_rating

GOOGLE_FACTCHECK_URL = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
GNEWS_SEARCH_URL = "https://gnews.io/api/v4/search"
NEWSDATA_LATEST_URL = "https://newsdata.io/api/1/latest"

# Widely recognized wire services, public broadcasters, newspapers of record,
# global scientific/health bodies, and IFCN-aligned fact-checkers.
TRUSTED_DOMAINS: frozenset[str] = frozenset(
    {
        "reuters.com",
        "apnews.com",
        "bbc.com",
        "bbc.co.uk",
        "npr.org",
        "pbs.org",
        "theguardian.com",
        "nytimes.com",
        "washingtonpost.com",
        "wsj.com",
        "ft.com",
        "bloomberg.com",
        "afp.com",
        "factcheck.afp.com",
        "snopes.com",
        "politifact.com",
        "factcheck.org",
        "fullfact.org",
        "leadstories.com",
        "altnews.in",
        "boomlive.in",
        "thehindu.com",
        "indianexpress.com",
        "economictimes.indiatimes.com",
        "nature.com",
        "science.org",
        "thelancet.com",
        "who.int",
        "cdc.gov",
        "nih.gov",
        "nasa.gov",
        "un.org",
        "dw.com",
        "france24.com",
        "aljazeera.com",
        "cnbc.com",
        "cnn.com",
    }
)


def extract_domain(url: str) -> str:
    """Extract normalized lowercase domain without leading www."""
    if not url:
        return ""
    parsed = urlparse(url)
    host = (parsed.netloc or "").lower().strip()
    if host.startswith("www."):
        host = host[4:]
    return host.split(":")[0]


def is_trusted_domain(domain: str) -> bool:
    """Return True if domain matches a trusted domain or one of its subdomains."""
    normalized = domain.lower().strip()
    if not normalized:
        return False
    return any(
        normalized == trusted or normalized.endswith(f".{trusted}")
        for trusted in TRUSTED_DOMAINS
    )


def _safe_http_error(service_name: str, exc: Exception) -> str:
    """Format a user-friendly error message without leaking query strings or API keys."""
    if isinstance(exc, httpx.TimeoutException):
        return f"{service_name} timed out."
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status == 429:
            return f"{service_name} daily quota or rate limit exceeded (HTTP 429)."
        if status in {401, 403}:
            return f"{service_name} rejected the API key or permissions (HTTP {status})."
        return f"{service_name} returned HTTP {status}."
    if isinstance(exc, httpx.RequestError):
        return f"Could not reach {service_name} due to a network error."
    return f"{service_name} failed unexpectedly ({type(exc).__name__})."


async def fetch_fact_checks(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    *,
    language: str = "en",
    page_size: int = 8,
) -> list[FactCheckSource]:
    """Query Google Fact Check Tools API (Claim Search)."""
    params = {
        "query": query,
        "key": api_key,
        "languageCode": language,
        "pageSize": page_size,
    }
    response = await client.get(GOOGLE_FACTCHECK_URL, params=params)
    response.raise_for_status()
    payload = response.json()

    results = _parse_factcheck_payload(payload)
    if not results:
        fallback_query = simplify_query(query, max_words=3)
        if fallback_query and fallback_query.lower() != query.lower():
            fallback_params = {**params, "query": fallback_query}
            fallback_response = await client.get(GOOGLE_FACTCHECK_URL, params=fallback_params)
            fallback_response.raise_for_status()
            results = _parse_factcheck_payload(fallback_response.json())
    return results


def _parse_factcheck_payload(payload: dict) -> list[FactCheckSource]:
    results: list[FactCheckSource] = []
    for claim_item in payload.get("claims", []):
        claim_text = claim_item.get("text", "")
        claimant = claim_item.get("claimant")
        for review in claim_item.get("claimReview", []):
            url = review.get("url")
            if not url:
                continue
            publisher = review.get("publisher") or {}
            textual_rating = review.get("textualRating") or "Unrated"
            results.append(
                FactCheckSource(
                    claim_text=claim_text,
                    claimant=claimant,
                    publisher_name=publisher.get("name") or publisher.get("site") or "Unknown publisher",
                    publisher_site=publisher.get("site"),
                    title=review.get("title"),
                    url=url,
                    review_date=review.get("reviewDate") or claim_item.get("claimDate"),
                    textual_rating=textual_rating,
                    normalized_rating=map_rating(textual_rating),
                    language_code=review.get("languageCode"),
                )
            )
    return results


async def fetch_gnews(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    *,
    language: str = "en",
    max_results: int = 8,
) -> list[NewsArticle]:
    """Query GNews API v4 for related live news articles."""
    params = {
        "q": query,
        "apikey": api_key,
        "lang": language,
        "max": max_results,
    }
    response = await client.get(GNEWS_SEARCH_URL, params=params)
    response.raise_for_status()
    payload = response.json()

    articles: list[NewsArticle] = []
    for item in payload.get("articles", []):
        url = item.get("url")
        title = item.get("title")
        if not url or not title:
            continue
        source = item.get("source") or {}
        source_url = source.get("url") or url
        domain = extract_domain(url) or extract_domain(source_url)
        articles.append(
            NewsArticle(
                title=title,
                description=item.get("description"),
                url=url,
                source_name=source.get("name") or domain or "Unknown source",
                domain=domain,
                published_at=item.get("publishedAt"),
                image_url=item.get("image"),
                is_trusted=is_trusted_domain(domain),
            )
        )
    return articles


async def fetch_newsdata(
    client: httpx.AsyncClient,
    query: str,
    api_key: str,
    *,
    language: str = "en",
    max_results: int = 8,
) -> list[NewsArticle]:
    """Query NewsData.io latest endpoint as an optional alternative to GNews."""
    params = {
        "q": query,
        "apikey": api_key,
        "language": language,
        "size": min(max_results, 10),
    }
    response = await client.get(NEWSDATA_LATEST_URL, params=params)
    response.raise_for_status()
    payload = response.json()

    articles: list[NewsArticle] = []
    for item in payload.get("results", []):
        url = item.get("link")
        title = item.get("title")
        if not url or not title:
            continue
        domain = extract_domain(url)
        articles.append(
            NewsArticle(
                title=title,
                description=item.get("description"),
                url=url,
                source_name=item.get("source_name") or item.get("source_id") or domain or "Unknown source",
                domain=domain,
                published_at=item.get("pubDate"),
                image_url=item.get("image_url"),
                is_trusted=is_trusted_domain(domain),
            )
        )
    return articles


async def query_sources_concurrently(
    query: str,
    settings: Settings,
    *,
    language: str = "en",
) -> tuple[list[FactCheckSource], list[NewsArticle], list[str], bool]:
    """Query fact-check and news APIs concurrently.

    Returns (fact_checks, news_articles, warnings, cacheable).
    """
    warnings: list[str] = []
    fact_checks: list[FactCheckSource] = []
    news_articles: list[NewsArticle] = []
    tasks = []
    task_names: list[str] = []
    had_error = False
    had_success = False

    async with httpx.AsyncClient(timeout=settings.http_timeout_seconds) as client:
        if settings.factcheck_configured:
            task_names.append("factcheck")
            tasks.append(
                fetch_fact_checks(
                    client,
                    query,
                    settings.google_factcheck_api_key,
                    language=language,
                )
            )
        else:
            warnings.append(
                "GOOGLE_FACTCHECK_API_KEY is not configured. Add it to .env to query published ClaimReview verdicts."
            )

        if settings.news_configured:
            task_names.append("news")
            if settings.news_provider == "newsdata":
                tasks.append(
                    fetch_newsdata(
                        client,
                        query,
                        settings.newsdata_api_key,
                        language=language,
                    )
                )
            else:
                tasks.append(
                    fetch_gnews(
                        client,
                        query,
                        settings.gnews_api_key,
                        language=language,
                    )
                )
        else:
            provider_var = (
                "NEWSDATA_API_KEY" if settings.news_provider == "newsdata" else "GNEWS_API_KEY"
            )
            warnings.append(
                f"{provider_var} is not configured. Add it to .env to fetch related live news articles."
            )

        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for name, result in zip(task_names, results):
                if isinstance(result, BaseException):
                    had_error = True
                    label = (
                        "Google Fact Check API"
                        if name == "factcheck"
                        else f"News API ({settings.news_provider})"
                    )
                    warnings.append(_safe_http_error(label, result))
                elif name == "factcheck":
                    had_success = True
                    fact_checks = result
                else:
                    had_success = True
                    news_articles = result

    # Prioritize trusted domains at the top of related news while keeping API order within groups.
    news_articles.sort(key=lambda article: (not article.is_trusted,))

    cacheable = had_success and not had_error
    return fact_checks, news_articles, warnings, cacheable
