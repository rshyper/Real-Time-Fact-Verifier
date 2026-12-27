"""Streamlit frontend for Real Time Fact Verifier."""

from __future__ import annotations

from collections import Counter
from datetime import datetime
from typing import Any

import pandas as pd
import streamlit as st

import api_client

st.set_page_config(
    page_title="Real Time Fact Verifier",
    page_icon=":material/fact_check:",
    layout="wide",
)

SAMPLE_CLAIMS: list[dict[str, str]] = [
    {
        "label": "Known true",
        "icon": ":material/verified:",
        "text": "minimum wage inflation 2025",
    },
    {
        "label": "Known false",
        "icon": ":material/cancel:",
        "text": "BREAKING!! Drinking bleach cures viral infections 100% real share before deleted https://t.co/abc",
    },
    {
        "label": "Misleading",
        "icon": ":material/warning:",
        "text": "NASA James Webb telescope photos galaxies",
    },
    {
        "label": "Old / recycled",
        "icon": ":material/history:",
        "text": "Drinking bleach cures viral infections",
    },
    {
        "label": "Brand-new unverified",
        "icon": ":material/help:",
        "text": "Local observatory discovers new comet near Orion 2026",
    },
]

LANGUAGE_OPTIONS: dict[str, str] = {
    "English": "en",
    "Hindi": "hi",
    "Spanish": "es",
    "French": "fr",
    "German": "de",
}

VERDICT_META: dict[str, dict[str, str]] = {
    "TRUE": {
        "label": "True",
        "title": "Verdict: True",
        "icon": ":material/verified:",
        "color": "green",
        "hex": "#16A34A",
    },
    "FALSE": {
        "label": "False",
        "title": "Verdict: False",
        "icon": ":material/cancel:",
        "color": "red",
        "hex": "#DC2626",
    },
    "MISLEADING": {
        "label": "Misleading",
        "title": "Verdict: Misleading",
        "icon": ":material/warning:",
        "color": "orange",
        "hex": "#EA580C",
    },
    "UNVERIFIED": {
        "label": "Unverified",
        "title": "Verdict: Unverified",
        "icon": ":material/help:",
        "color": "blue",
        "hex": "#2563EB",
    },
}


def format_date(raw_date: str | None) -> str:
    """Format an ISO timestamp/date string cleanly for display."""
    if not raw_date:
        return "Date unavailable"
    try:
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y")
    except ValueError:
        return raw_date[:10]


def format_timestamp(raw_date: str | None) -> str:
    """Format an ISO timestamp with time for check metadata."""
    if not raw_date:
        return "Unknown"
    try:
        dt = datetime.fromisoformat(raw_date.replace("Z", "+00:00"))
        return dt.strftime("%b %d, %Y · %H:%M UTC")
    except ValueError:
        return raw_date


def load_sample_claim(claim_text: str) -> None:
    st.session_state["claim_input"] = claim_text
    st.session_state["last_error"] = None


def open_history_item(index: int) -> None:
    history: list[dict[str, Any]] = st.session_state["history"]
    if 0 <= index < len(history):
        entry = history[index]
        st.session_state["claim_input"] = str(entry.get("original_claim", ""))
        st.session_state["last_result"] = entry
        st.session_state["last_error"] = None


def clear_current_result() -> None:
    st.session_state["claim_input"] = ""
    st.session_state["last_result"] = None
    st.session_state["last_error"] = None


def add_to_history(item: dict[str, Any]) -> None:
    query = str(item.get("cleaned_query", "")).lower()
    existing = [
        entry
        for entry in st.session_state["history"]
        if str(entry.get("cleaned_query", "")).lower() != query
    ]
    st.session_state["history"] = [item, *existing][:5]


def build_rating_chart(fact_checks: list[dict[str, Any]]) -> None:
    counts = Counter(
        str(fc.get("normalized_rating", "UNVERIFIED")).upper() for fc in fact_checks
    )
    order = ["TRUE", "FALSE", "MISLEADING", "UNVERIFIED"]
    rows = [
        {
            "Rating": VERDICT_META[label]["label"],
            "Count": counts[label],
            "itemStyle": {"color": VERDICT_META[label]["hex"]},
        }
        for label in order
        if counts[label] > 0
    ]
    if not rows:
        return

    chart_df = pd.DataFrame(
        [{"Rating": r["Rating"], "Count": r["Count"]} for r in rows]
    )
    summary_parts = [f"{r['Rating']}: {r['Count']}" for r in rows]
    alt_text = "Fact-check rating breakdown — " + ", ".join(summary_parts)

    st.echarts_chart(
        {
            "tooltip": {"trigger": "axis", "axisPointer": {"type": "shadow"}},
            "grid": {"left": 12, "right": 24, "top": 12, "bottom": 12, "containLabel": True},
            "dataset": {"source": chart_df},
            "xAxis": {"type": "value", "minInterval": 1, "splitLine": {"show": True}},
            "yAxis": {"type": "category", "inverse": True},
            "series": [
                {
                    "type": "bar",
                    "barMaxWidth": 28,
                    "label": {"show": True, "position": "right"},
                    "data": [
                        {"value": r["Count"], "itemStyle": r["itemStyle"]}
                        for r in rows
                    ],
                }
            ],
        },
        height=175,
        alt=alt_text,
    )


# Initialize session state in one clear place.
st.session_state.setdefault("claim_input", "")
st.session_state.setdefault("last_result", None)
st.session_state.setdefault("last_error", None)
st.session_state.setdefault("history", [])
st.session_state.setdefault("trusted_only", False)

backend_url = api_client.resolve_backend_url(st.secrets)
health = api_client.check_backend_health(backend_url)

with st.sidebar:
    st.subheader("Quick examples", icon=":material/bolt:")
    st.caption("Load a claim to test every verdict path.")
    for idx, sample in enumerate(SAMPLE_CLAIMS):
        st.button(
            sample["label"],
            icon=sample["icon"],
            key=f"sample_{idx}_{sample['label'].lower().replace(' ', '_').replace('/', '_')}",
            on_click=load_sample_claim,
            args=(sample["text"],),
            width="stretch",
        )

    if st.session_state["history"]:
        st.space("small")
        st.subheader("Recent checks", icon=":material/history:")
        for idx, entry in enumerate(st.session_state["history"]):
            verdict_code = str(entry.get("verdict", "UNVERIFIED")).upper()
            meta = VERDICT_META.get(verdict_code, VERDICT_META["UNVERIFIED"])
            short_query = str(entry.get("cleaned_query") or entry.get("original_claim", ""))
            if len(short_query) > 34:
                short_query = short_query[:33].rstrip() + "…"
            st.button(
                short_query,
                icon=meta["icon"],
                key=f"history_{idx}",
                on_click=open_history_item,
                args=(idx,),
                width="stretch",
                help=f"Verdict: {meta['label']}",
            )

    st.space("small")
    with st.card("System status", icon=":material/dns:", border=True):
        if health.reachable:
            st.badge("API connected", icon=":material/check_circle:", color="green")
            st.caption(f"Endpoint: `{backend_url}`")
            fc_state = ":green[Ready]" if health.factcheck_configured else ":red[Missing key]"
            news_state = ":green[Ready]" if health.news_configured else ":red[Missing key]"
            st.markdown(f"**Fact Check API:** {fc_state}")
            st.markdown(f"**News ({health.news_provider}):** {news_state}")
        else:
            st.badge("API offline", icon=":material/error:", color="red")
            st.caption(health.detail)

# Top hero header
with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(gap=None):
        st.title("Real Time Fact Verifier", icon=":material/fact_check:", anchor=False)
        st.caption(
            "Verify headlines, viral forwards, and claims against published ClaimReview verdicts and live news coverage."
        )
    with st.container(horizontal=True, horizontal_alignment="right", width="content"):
        if health.reachable:
            st.badge("Live", icon=":material/wifi:", color="green")
        else:
            st.badge("Backend offline", icon=":material/wifi_off:", color="red")
        if st.session_state["last_result"] is not None:
            st.button(
                "Clear",
                icon=":material/close:",
                type="tertiary",
                on_click=clear_current_result,
            )

# Main input card
with st.form("verify_form", border=True):
    claim = st.text_area(
        "Claim or headline",
        key="claim_input",
        placeholder="Paste a headline, WhatsApp forward, or URL-heavy claim — spam phrases, emojis, and links are cleaned automatically.",
        height=110,
        max_chars=1000,
    )
    with st.container(horizontal=True, vertical_alignment="bottom"):
        language_label = st.selectbox(
            "Language",
            options=list(LANGUAGE_OPTIONS.keys()),
            key="language_select",
        )
        bypass_cache = st.toggle(
            "Fresh check (bypass cache)",
            value=False,
            key="bypass_cache_toggle",
            help="Skip the SQLite cache and query external APIs directly.",
        )
        submitted = st.form_submit_button(
            "Verify claim",
            type="primary",
            icon=":material/search:",
        )

if submitted:
    cleaned_input = claim.strip()
    if len(cleaned_input) < 3:
        st.session_state["last_error"] = "Enter at least 3 characters to verify a claim."
        st.session_state["last_result"] = None
    else:
        with st.spinner("Cleaning claim and checking fact-check + live news APIs..."):
            try:
                response_data = api_client.verify_claim(
                    cleaned_input,
                    backend_url,
                    language=LANGUAGE_OPTIONS[language_label],
                    bypass_cache=bypass_cache,
                )
                st.session_state["last_result"] = response_data
                st.session_state["last_error"] = None
                add_to_history(response_data)
            except api_client.BackendError as exc:
                st.session_state["last_result"] = None
                st.session_state["last_error"] = str(exc)

if st.session_state["last_error"]:
    st.error(
        st.session_state["last_error"],
        title="Verification failed",
        icon=":material/error:",
    )

result: dict[str, Any] | None = st.session_state["last_result"]

if not result and not st.session_state["last_error"]:
    st.space("small")
    st.subheader("How it works", icon=":material/auto_awesome:")
    with st.grid(3, gap="medium"):
        with st.card(
            "1. Clean input",
            icon=":material/cleaning_services:",
            caption="Regex preprocessing",
            elevated=True,
        ):
            st.markdown(
                "Strips URLs, emojis, hashtags, and spam phrases into a concise search query without ML overhead."
            )
        with st.card(
            "2. Cross-check concurrently",
            icon=":material/sync:",
            caption="Fact Check + News APIs",
            elevated=True,
        ):
            st.markdown(
                "Checks the SQLite cache first, then queries ClaimReview verdicts and live news articles in parallel."
            )
        with st.card(
            "3. Verdict & trust signals",
            icon=":material/shield:",
            caption="4-label consensus",
            elevated=True,
        ):
            st.markdown(
                "Classifies claims as **True**, **False**, **Misleading**, or **Unverified**, flagging recycled checks and trusted outlets."
            )

if result:
    verdict = str(result.get("verdict", "UNVERIFIED")).upper()
    meta = VERDICT_META.get(verdict, VERDICT_META["UNVERIFIED"])
    explanation = str(result.get("explanation", ""))
    fact_checks = result.get("fact_checks") or []
    news_articles = result.get("news_articles") or []
    trusted_count = sum(1 for a in news_articles if a.get("is_trusted"))

    # Verdict status banner
    if verdict == "TRUE":
        st.success(explanation, title=meta["title"], icon=meta["icon"])
    elif verdict == "FALSE":
        st.error(explanation, title=meta["title"], icon=meta["icon"])
    elif verdict == "MISLEADING":
        st.warning(explanation, title=meta["title"], icon=meta["icon"])
    else:
        st.info(explanation, title=meta["title"], icon=meta["icon"])

    # Status badges & cleaned query metadata
    with st.container(horizontal=True, vertical_alignment="center"):
        st.badge(
            f"Search query: {result.get('cleaned_query', '')}",
            icon=":material/search:",
            color="gray",
        )
        if result.get("cached"):
            st.badge("Served from SQLite cache", icon=":material/database:", color="violet")
        if result.get("is_recycled_claim"):
            newest_date = format_date(result.get("newest_review_date"))
            st.badge(
                f"Older / recycled ({newest_date})",
                icon=":material/history:",
                color="orange",
            )
        st.caption(f"Checked {format_timestamp(result.get('checked_at'))}")

    for warning_msg in result.get("warnings") or []:
        st.warning(str(warning_msg), icon=":material/info:")

    # 4-KPI dashboard summary row
    date_span = None
    if result.get("oldest_review_date") and result.get("newest_review_date"):
        oldest = format_date(result.get("oldest_review_date"))
        newest = format_date(result.get("newest_review_date"))
        date_span = oldest if oldest == newest else f"{oldest} – {newest}"

    with st.grid(4, gap="medium"):
        st.metric(
            "Overall verdict",
            meta["label"],
            border=True,
            height="stretch",
        )
        st.metric(
            "Fact-check reviews",
            str(len(fact_checks)),
            help=f"Review window: {date_span}" if date_span else "No matching reviews found",
            border=True,
            height="stretch",
        )
        st.metric(
            "Related news",
            str(len(news_articles)),
            border=True,
            height="stretch",
        )
        st.metric(
            "Trusted news domains",
            f"{trusted_count} / {len(news_articles)}" if news_articles else "0",
            border=True,
            height="stretch",
        )

    # Optional visual rating breakdown chart when reviews exist
    if fact_checks:
        with st.card(
            "Rating distribution",
            icon=":material/bar_chart:",
            caption=f"Normalized publisher verdicts ({len(fact_checks)} review{'s' if len(fact_checks) != 1 else ''})",
            border=True,
        ):
            build_rating_chart(fact_checks)

    # Organized tabbed evidence explorer
    fc_tab, news_tab, details_tab = st.tabs(
        [
            f":material/verified_user: Fact-check sources ({len(fact_checks)})",
            f":material/newspaper: Related news ({len(news_articles)})",
            ":material/data_object: Query details",
        ]
    )

    with fc_tab:
        if not fact_checks:
            with st.container(border=True):
                st.markdown("**No published ClaimReview matches found**")
                st.caption(
                    "This claim may be too new, too specific, or not yet reviewed by a global fact-checking publisher. Check the Related news tab for corroboration."
                )
        else:
            with st.grid(2, gap="medium"):
                for idx, fc in enumerate(fact_checks):
                    normalized = str(fc.get("normalized_rating", "UNVERIFIED")).upper()
                    fc_meta = VERDICT_META.get(normalized, VERDICT_META["UNVERIFIED"])
                    publisher = fc.get("publisher_name") or "Unknown publisher"
                    textual_rating = fc.get("textual_rating") or "Unrated"
                    review_date = format_date(fc.get("review_date"))
                    claim_text = fc.get("claim_text") or ""
                    title = fc.get("title") or ""
                    url = fc.get("url")

                    with st.card(
                        publisher,
                        icon=":material/fact_check:",
                        caption=f"Reviewed {review_date}",
                        key=f"fc_card_{idx}",
                        elevated=True,
                        height="stretch",
                    ):
                        st.badge(
                            f"{fc_meta['label'].upper()}: {textual_rating}",
                            icon=fc_meta["icon"],
                            color=fc_meta["color"],
                        )
                        if claim_text:
                            st.markdown(f"> {claim_text}")
                        if title and title != claim_text:
                            st.caption(title)
                        st.space("stretch")
                        if url:
                            st.link_button(
                                "Open fact-check",
                                url=str(url),
                                icon=":material/open_in_new:",
                                width="stretch",
                            )

    with news_tab:
        if not news_articles:
            with st.container(border=True):
                st.markdown("**No related news articles returned**")
                st.caption(
                    "Try simplifying the headline, switching language, or waiting a couple seconds if the news API rate limit was hit."
                )
        else:
            trusted_only = st.toggle(
                "Show trusted domains only",
                key="trusted_only",
                help="Filter coverage to recognized wire services, public broadcasters, newspapers of record, and official bodies.",
            )
            visible_articles = (
                [a for a in news_articles if a.get("is_trusted")]
                if trusted_only
                else news_articles
            )
            if not visible_articles:
                st.caption(
                    "No trusted-domain articles matched this query. Turn off the filter above to view all returned news coverage."
                )
            else:
                with st.grid(2, gap="medium"):
                    for idx, article in enumerate(visible_articles):
                        title = article.get("title") or "Untitled article"
                        description = article.get("description") or ""
                        source_name = article.get("source_name") or "Unknown source"
                        domain = article.get("domain") or ""
                        published = format_date(article.get("published_at"))
                        url = article.get("url")
                        is_trusted = bool(article.get("is_trusted", False))

                        caption_parts = [p for p in (source_name, domain, published) if p]
                        with st.card(
                            title,
                            icon=":material/article:",
                            caption=" · ".join(caption_parts),
                            key=f"news_card_{idx}",
                            elevated=True,
                            height="stretch",
                        ):
                            if is_trusted:
                                st.badge(
                                    "Trusted domain",
                                    icon=":material/shield:",
                                    color="green",
                                )
                            if description:
                                st.markdown(description)
                            st.space("stretch")
                            if url:
                                st.link_button(
                                    "Read article",
                                    url=str(url),
                                    icon=":material/open_in_new:",
                                    width="stretch",
                                )

    with details_tab:
        with st.grid(2, gap="medium"):
            with st.card("Input preprocessing", icon=":material/transform:", border=True):
                st.markdown("**Original input**")
                st.code(str(result.get("original_claim", "")), language=None)
                st.markdown("**Cleaned search query**")
                st.code(str(result.get("cleaned_query", "")), language=None)
            with st.card("Review metadata", icon=":material/info:", border=True):
                st.markdown(f"**Cached:** `{result.get('cached', False)}`")
                st.markdown(f"**Recycled claim (>180 days):** `{result.get('is_recycled_claim', False)}`")
                st.markdown(f"**Oldest review date:** `{result.get('oldest_review_date') or 'N/A'}`")
                st.markdown(f"**Newest review date:** `{result.get('newest_review_date') or 'N/A'}`")
                st.markdown(f"**Checked at:** `{result.get('checked_at') or 'N/A'}`")
        with st.expander("Raw API JSON response", icon=":material/code:"):
            st.json(result)
