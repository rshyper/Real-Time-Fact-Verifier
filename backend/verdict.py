"""Map diverse ClaimReview publisher ratings to 4 canonical verdict labels."""

from __future__ import annotations

import re
from collections import Counter
from datetime import datetime, timezone

from backend.schemas import FactCheckSource, VerdictLabel

# Order matters: check UNVERIFIED and compound MISLEADING phrases BEFORE bare true/false.
_UNVERIFIED_PATTERNS = re.compile(
    r"""(?i)\b(?:
        unverified|
        unproven|
        not\s+proven|
        no\s+evidence|
        insufficient\s+evidence|
        lack(?:s|ing)?\s+evidence|
        needs?\s+(?:more\s+)?evidence|
        inconclusive|
        undetermined|
        unconfirmed|
        pending|
        unrated|
        not\s+yet\s+verified|
        cannot\s+(?:be\s+)?(?:verified|confirmed|determined)|
        unable\s+to\s+verify
    )\b""",
    re.VERBOSE,
)

# Note: "mostly true" is handled as TRUE below; "mostly false" / "half true" / "partly" map here.
_MISLEADING_PATTERNS = re.compile(
    r"""(?i)\b(?:
        misleading|
        mostly\s+false|
        part(?:ly|ially)\s+(?:true|false|accurate|incorrect|wrong|misleading)|
        half[\s-]+true|
        half[\s-]+false|
        mixture|
        mixed|
        missing\s+context|
        lack(?:s|ing)?\s+context|
        needs?\s+context|
        out\s+of\s+context|
        without\s+context|
        deceptive|
        manipulated|
        altered|
        doctored|
        edited\s+(?:video|image|photo|audio)|
        miscaptioned|
        misattributed|
        exaggerated|
        overstated|
        cherry[\s-]?pick(?:s|ed|ing)?|
        flawed|
        distort(?:s|ed|ing)?|
        spin|
        satire|
        satirical|
        parody|
        labeled\s+satire|
        miscarried\s+context|
        flip[\s-]?flop|
        misrepresented|
        inconsistent|
        old\s+(?:video|photo|image|post)|
        outdated|
        recycled|
        half\s+truth|
        complicated|
        nuanced|
        two\s+pinocchios|
        three\s+pinocchios|
        2\s+pinocchios|
        3\s+pinocchios|
        mostly\s+inaccurate|
        partly\s+correct
    )\b""",
    re.VERBOSE,
)

_FALSE_PATTERNS = re.compile(
    r"""(?i)\b(?:
        false|
        pants\s+on\s+fire|
        four\s+pinocchios|
        4\s+pinocchios|
        fabricated|
        fabrication|
        hoax|
        fake|
        debunked|
        not\s+true|
        untrue|
        inaccurate|
        incorrect|
        wrong|
        baseless|
        unfounded|
        no\s+basis|
        never\s+happened|
        scam|
        fraud|
        bogus|
        lie|
        lies|
        fiction|
        fictitious|
        disproven|
        refuted|
        myth|
        conspiracy|
        deepfake|
        ai[\s-]+generated
    )\b""",
    re.VERBOSE,
)

_TRUE_PATTERNS = re.compile(
    r"""(?i)\b(?:
        mostly\s+true|
        true|
        correct|
        accurate|
        verified|
        confirmed|
        authentic|
        genuine|
        real|
        legitimate|
        factual|
        substantiated|
        supported\s+by\s+evidence|
        valid|
        right
    )\b""",
    re.VERBOSE,
)


def map_rating(textual_rating: str | None) -> VerdictLabel:
    """Normalize a publisher's free-text rating to TRUE, FALSE, MISLEADING, or UNVERIFIED."""
    if not textual_rating or not textual_rating.strip():
        return "UNVERIFIED"

    rating = textual_rating.strip()

    if _UNVERIFIED_PATTERNS.search(rating):
        return "UNVERIFIED"

    if _MISLEADING_PATTERNS.search(rating):
        return "MISLEADING"

    if _FALSE_PATTERNS.search(rating):
        return "FALSE"

    if _TRUE_PATTERNS.search(rating):
        return "TRUE"

    return "UNVERIFIED"


def _parse_iso_date(raw_date: str | None) -> datetime | None:
    if not raw_date:
        return None
    normalized = raw_date.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(normalized)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        pass

    # Fallback for plain YYYY-MM-DD
    try:
        dt = datetime.strptime(raw_date.strip()[:10], "%Y-%m-%d")
        return dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def analyze_review_dates(
    sources: list[FactCheckSource],
    *,
    recycled_threshold_days: int = 180,
    now: datetime | None = None,
) -> tuple[bool, str | None, str | None]:
    """Detect older/recycled claims based on ClaimReview publication dates."""
    parsed_dates: list[tuple[datetime, str]] = []
    for source in sources:
        dt = _parse_iso_date(source.review_date)
        if dt is not None:
            parsed_dates.append((dt, dt.date().isoformat()))

    if not parsed_dates:
        return False, None, None

    parsed_dates.sort(key=lambda item: item[0])
    oldest_date = parsed_dates[0][1]
    newest_dt, newest_date = parsed_dates[-1]

    reference_now = now or datetime.now(timezone.utc)
    age_days = (reference_now - newest_dt).days
    is_recycled = age_days >= recycled_threshold_days
    return is_recycled, oldest_date, newest_date


def aggregate_verdict(
    sources: list[FactCheckSource],
    news_count: int = 0,
    *,
    recycled_threshold_days: int = 180,
    now: datetime | None = None,
) -> tuple[VerdictLabel, str, bool, str | None, str | None]:
    """Aggregate normalized ClaimReview ratings into a single verdict and explanation."""
    is_recycled, oldest_date, newest_date = analyze_review_dates(
        sources,
        recycled_threshold_days=recycled_threshold_days,
        now=now,
    )

    if not sources:
        if news_count > 0:
            explanation = (
                f"No published ClaimReview fact-checks matched this query yet, "
                f"but {news_count} related news article(s) were found. "
                "Treat this claim as unverified until corroborated by independent sources."
            )
        else:
            explanation = (
                "No published fact-checks or matching news articles were found for this claim."
            )
        return "UNVERIFIED", explanation, False, None, None

    counts = Counter(source.normalized_rating for source in sources)
    decisive_counts = {
        label: counts[label]
        for label in ("FALSE", "MISLEADING", "TRUE")
        if counts[label] > 0
    }

    if not decisive_counts:
        verdict: VerdictLabel = "UNVERIFIED"
        explanation = (
            f"Found {len(sources)} matching fact-check review(s), "
            "but none reached a decisive true, false, or misleading rating."
        )
    elif "TRUE" in decisive_counts and "FALSE" in decisive_counts:
        verdict = "MISLEADING"
        explanation = (
            f"Conflicting fact-check ratings found across {len(sources)} review(s) "
            f"(TRUE: {counts['TRUE']}, FALSE: {counts['FALSE']}, "
            f"MISLEADING: {counts['MISLEADING']}). Review the individual sources carefully."
        )
    else:
        max_count = max(decisive_counts.values())
        tied = [label for label, count in decisive_counts.items() if count == max_count]
        # Conservative tie-breaking: MISLEADING > FALSE > TRUE
        for candidate in ("MISLEADING", "FALSE", "TRUE"):
            if candidate in tied:
                verdict = candidate
                break

        summary_parts = [
            f"{label}: {counts[label]}"
            for label in ("TRUE", "FALSE", "MISLEADING", "UNVERIFIED")
            if counts[label] > 0
        ]
        explanation = (
            f"Based on {len(sources)} published fact-check review(s) "
            f"({', '.join(summary_parts)}), the overall verdict is {verdict}."
        )

    if is_recycled and newest_date:
        explanation += (
            f" Note: the most recent matching fact-check is from {newest_date}, "
            "so this may be an older or recycled claim."
        )

    return verdict, explanation, is_recycled, oldest_date, newest_date
